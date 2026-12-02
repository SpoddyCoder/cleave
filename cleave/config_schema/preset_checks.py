"""Preset check settings in the user config (app-wide, not per project).

``vet_load_errors`` and ``vet_too_dark`` check presets that Populate list,
Generate, and a new project's first fill pick, and swap out the ones that
fail. ``dark_strictness`` sets how dim a preset must be for the too-dark
check to fail it, for scans and picks alike. ``rates`` holds the measured
seconds per preset for each check, written after every scan so estimates
match this machine.
"""

from __future__ import annotations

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

DarkStrictness = Literal["lenient", "normal", "strict"]
DARK_STRICTNESS: tuple[DarkStrictness, ...] = ("lenient", "normal", "strict")

DEFAULT_VET_LOAD_ERRORS = False
DEFAULT_VET_TOO_DARK = False
DEFAULT_DARK_STRICTNESS: DarkStrictness = "normal"


@dataclass(frozen=True)
class PresetCheckSettings:
    vet_load_errors: bool = DEFAULT_VET_LOAD_ERRORS
    vet_too_dark: bool = DEFAULT_VET_TOO_DARK
    dark_strictness: DarkStrictness = DEFAULT_DARK_STRICTNESS
    rates: dict[str, float] = field(default_factory=dict)


def _parse_bool(raw: Any, _ctx: ParseCtx, label: str) -> bool:
    if not isinstance(raw, bool):
        raise ValueError(f"{label} must be true or false")
    return raw


def _parse_strictness(raw: Any, _ctx: ParseCtx, label: str) -> DarkStrictness:
    if raw not in DARK_STRICTNESS:
        raise ValueError(f"{label} must be one of {', '.join(DARK_STRICTNESS)}")
    return raw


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
    FieldDescriptor(
        "dark_strictness", DEFAULT_DARK_STRICTNESS, _parse_strictness, dump_scalar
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
        dark_strictness=parsed["dark_strictness"],
        rates=dict(parsed["rates"]),
    )


def dump_preset_checks_section(settings: PresetCheckSettings) -> dict[str, Any]:
    values = {
        "vet_load_errors": settings.vet_load_errors,
        "vet_too_dark": settings.vet_too_dark,
        "dark_strictness": settings.dark_strictness,
        "rates": settings.rates,
    }
    return dump_fields(PRESET_CHECKS_FIELDS, values, PersistCtx(cfg=None, session=None))
