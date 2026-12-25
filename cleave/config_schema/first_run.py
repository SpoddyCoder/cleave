"""First-run state in the user config: which first-run steps were completed.

The welcome step owns ``welcome_done``. Missing presets bring the step back on
every launch; missing model weights bring it back only until it is completed.
The latency setup prompt owns ``latency_setup_done``; it shows in the editor
until the user answers it once. ``preview_quality_detected`` is set once the
editor has chosen the preview quality from the graphics renderer.
``high_precision_fallback_noticed`` is set once the editor has said that this
computer renders at 8 bits. ``favourites_noticed`` names the list of Cleave
favourites the editor last said could be imported.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from cleave.config_schema.descriptors import (
    FieldDescriptor,
    ParseCtx,
    PersistCtx,
    as_mapping,
    dump_fields,
    dump_scalar,
    parse_field,
)

FIRST_RUN_SECTION_KEY = "first_run"

DEFAULT_WELCOME_DONE = False
DEFAULT_LATENCY_SETUP_DONE = False
DEFAULT_PREVIEW_QUALITY_DETECTED = False
DEFAULT_HIGH_PRECISION_FALLBACK_NOTICED = False
DEFAULT_FAVOURITES_NOTICED = ""


@dataclass(frozen=True)
class FirstRunState:
    """``welcome_done`` is True once the user downloaded or skipped in the step.

    ``latency_setup_done`` is True once the user answered the latency setup
    prompt (OK or Cancel). ``preview_quality_detected`` is True once the
    editor checked the graphics renderer and chose a preview quality for it.
    ``high_precision_fallback_noticed`` is True once the editor showed that
    High precision rendering fell back to 8 bits on this computer. ``favourites_noticed`` is the
    fingerprint of the shipped favourites last announced, empty before the
    first (see ``cleave.shipped_favourites``).
    """

    welcome_done: bool = DEFAULT_WELCOME_DONE
    latency_setup_done: bool = DEFAULT_LATENCY_SETUP_DONE
    preview_quality_detected: bool = DEFAULT_PREVIEW_QUALITY_DETECTED
    high_precision_fallback_noticed: bool = DEFAULT_HIGH_PRECISION_FALLBACK_NOTICED
    favourites_noticed: str = DEFAULT_FAVOURITES_NOTICED


def _parse_bool(raw: Any, _ctx: ParseCtx, label: str) -> bool:
    if not isinstance(raw, bool):
        raise ValueError(f"{label} must be true or false")
    return raw


def _parse_text(raw: Any, _ctx: ParseCtx, label: str) -> str:
    if not isinstance(raw, str):
        raise ValueError(f"{label} must be text")
    return raw


FIRST_RUN_FIELDS: tuple[FieldDescriptor, ...] = (
    FieldDescriptor(
        "welcome_done",
        DEFAULT_WELCOME_DONE,
        _parse_bool,
        dump_scalar,
    ),
    FieldDescriptor(
        "latency_setup_done",
        DEFAULT_LATENCY_SETUP_DONE,
        _parse_bool,
        dump_scalar,
    ),
    FieldDescriptor(
        "preview_quality_detected",
        DEFAULT_PREVIEW_QUALITY_DETECTED,
        _parse_bool,
        dump_scalar,
    ),
    FieldDescriptor(
        "high_precision_fallback_noticed",
        DEFAULT_HIGH_PRECISION_FALLBACK_NOTICED,
        _parse_bool,
        dump_scalar,
    ),
    FieldDescriptor(
        "favourites_noticed",
        DEFAULT_FAVOURITES_NOTICED,
        _parse_text,
        dump_scalar,
    ),
)


def parse_first_run_section(data: dict[str, Any]) -> FirstRunState:
    section = as_mapping(data.get(FIRST_RUN_SECTION_KEY), FIRST_RUN_SECTION_KEY)
    ctx = ParseCtx()
    parsed = {
        field.yaml_key: parse_field(section, field, ctx, FIRST_RUN_SECTION_KEY)
        for field in FIRST_RUN_FIELDS
    }
    return FirstRunState(
        welcome_done=parsed["welcome_done"],
        latency_setup_done=parsed["latency_setup_done"],
        preview_quality_detected=parsed["preview_quality_detected"],
        high_precision_fallback_noticed=parsed["high_precision_fallback_noticed"],
        favourites_noticed=parsed["favourites_noticed"],
    )


def dump_first_run_section(state: FirstRunState) -> dict[str, Any]:
    values = {
        "welcome_done": state.welcome_done,
        "latency_setup_done": state.latency_setup_done,
        "preview_quality_detected": state.preview_quality_detected,
        "high_precision_fallback_noticed": state.high_precision_fallback_noticed,
        "favourites_noticed": state.favourites_noticed,
    }
    return dump_fields(FIRST_RUN_FIELDS, values, PersistCtx(cfg=None, session=None))
