"""Render layout YAML parse, serialize, and defaults.

The mode (stack or split), the split's regions and their transition, and the
stack-only highlight rolloff, chroma boost, and visual limiter.
"""

from __future__ import annotations

from typing import Any, Literal

from cleave.blend_modes import BLEND_MODES, BlendMode
from cleave.config_schema.descriptors import (
    FieldDescriptor,
    ParseCtx,
    PersistCtx,
    SchemaField,
    dump_scalar,
    parse_section_fields,
    require_non_negative_number,
)
from cleave.song_length import (
    SongLengthUnit,
    clamp_song_length,
    parse_song_length_unit,
)
from cleave.config_schema.render.stack import (
    CHROMA_BOOST_SECTION,
    HIGHLIGHT_ROLLOFF_SECTION,
    VISUAL_LIMITER_SECTION,
    default_chroma_boost_runtime_values,
    default_highlight_rolloff_runtime_values,
    default_visual_limiter_runtime_values,
)

# How layers share the frame: stacked with their own blend mode and opacity,
# or split into one region per layer by a pattern.
LayoutMode = Literal["stack", "split"]

LAYOUT_MODES: tuple[LayoutMode, ...] = ("stack", "split")

SplitPattern = Literal["strips", "bars", "radial", "checker", "plasma"]

SPLIT_PATTERNS: tuple[SplitPattern, ...] = (
    "strips",
    "bars",
    "radial",
    "checker",
    "plasma",
)

DEFAULT_RENDER_LAYOUT_MODE: LayoutMode = "stack"
DEFAULT_RENDER_LAYOUT_PATTERN: SplitPattern = "strips"
DEFAULT_RENDER_LAYOUT_FEATHER_PCT = 40
DEFAULT_RENDER_LAYOUT_DENSITY = 1.0
# Plasma has no region per layer to start from, and is only a few blobs at 1.0x.
DEFAULT_RENDER_LAYOUT_PLASMA_DENSITY = 5.0
DEFAULT_RENDER_LAYOUT_INVERT = False
DEFAULT_RENDER_LAYOUT_SEED = 0
SPLIT_SEED_MAX = 2_147_483_647
DEFAULT_RENDER_LAYOUT_TRANSITION = 1.0
DEFAULT_RENDER_LAYOUT_TRANSITION_UNIT: SongLengthUnit = "beats"
DEFAULT_RENDER_LAYOUT_LOCKED = False
# How the split screen, as one picture, goes over the layers behind it. Solid at
# full opacity hides them.
DEFAULT_RENDER_LAYOUT_SPLIT_BLEND_MODE: BlendMode = "solid"
DEFAULT_RENDER_LAYOUT_SPLIT_OPACITY_PCT = 100
# One switch for every Washout Guard: highlight rolloff, chroma boost, and
# the visual limiter. Each keeps its own setting.
DEFAULT_RENDER_LAYOUT_WASHOUT_GUARDS = True
SPLIT_DENSITY_MIN = 1.0
SPLIT_DENSITY_MAX = 10.0
SPLIT_DENSITY_STEP = 0.1
SPLIT_DENSITY_STEP_LARGE = 1.0
LAYOUT_TRANSITION_MAX = 5.0
SPLIT_FEATHER_PCT_MIN = 0
SPLIT_FEATHER_PCT_MAX = 100
SPLIT_FEATHER_PCT_STEP = 1
SPLIT_FEATHER_PCT_STEP_LARGE = 10


def clamp_split_density(value: float) -> float:
    return round(
        max(SPLIT_DENSITY_MIN, min(SPLIT_DENSITY_MAX, float(value))),
        1,
    )


def default_split_density(pattern: SplitPattern) -> float:
    """The density *pattern* starts at."""
    if pattern == "plasma":
        return DEFAULT_RENDER_LAYOUT_PLASMA_DENSITY
    return DEFAULT_RENDER_LAYOUT_DENSITY


def clamp_layout_transition(
    value: float, unit: SongLengthUnit = "seconds"
) -> float:
    """*value* as a length *unit* allows: the nearest step for beats or bars."""
    return clamp_song_length(value, unit, max_seconds=LAYOUT_TRANSITION_MAX)


def clamp_split_feather_pct(value: int) -> int:
    return max(
        SPLIT_FEATHER_PCT_MIN,
        min(SPLIT_FEATHER_PCT_MAX, int(value)),
    )


def clamp_split_opacity_pct(value: int) -> int:
    return max(0, min(100, int(value)))


def _parse_split_blend_mode(
    value: Any,
    _ctx: ParseCtx,
    label: str = "render.layout.split_blend_mode",
) -> BlendMode:
    if value not in BLEND_MODES:
        allowed = ", ".join(f"'{item}'" for item in BLEND_MODES)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value  # type: ignore[return-value]


def _parse_layout_mode(
    value: Any,
    _ctx: ParseCtx,
    label: str = "render.layout.mode",
) -> LayoutMode:
    if value not in LAYOUT_MODES:
        allowed = ", ".join(f"'{item}'" for item in LAYOUT_MODES)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value  # type: ignore[return-value]


def _parse_split_pattern(
    value: Any,
    _ctx: ParseCtx,
    label: str = "render.layout.pattern",
) -> SplitPattern:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in SPLIT_PATTERNS:
        allowed = ", ".join(f"'{item}'" for item in SPLIT_PATTERNS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value  # type: ignore[return-value]


def _parse_split_seed(
    value: Any,
    _ctx: ParseCtx,
    label: str = "render.layout.seed",
) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be an integer") from exc


RENDER_LAYOUT_FIELDS: tuple[SchemaField, ...] = (
    FieldDescriptor(
        "mode",
        DEFAULT_RENDER_LAYOUT_MODE,
        _parse_layout_mode,
        dump_scalar,
    ),
    FieldDescriptor(
        "locked",
        DEFAULT_RENDER_LAYOUT_LOCKED,
        lambda raw, _ctx, _label: bool(raw),
        dump_scalar,
    ),
    FieldDescriptor(
        "pattern",
        DEFAULT_RENDER_LAYOUT_PATTERN,
        _parse_split_pattern,
        dump_scalar,
    ),
    FieldDescriptor(
        "density",
        DEFAULT_RENDER_LAYOUT_DENSITY,
        lambda raw, _ctx, label: clamp_split_density(
            float(require_non_negative_number(raw, label))
        ),
        dump_scalar,
    ),
    FieldDescriptor(
        "feather_pct",
        DEFAULT_RENDER_LAYOUT_FEATHER_PCT,
        lambda raw, _ctx, _label: clamp_split_feather_pct(int(float(raw))),
        dump_scalar,
    ),
    FieldDescriptor(
        "invert",
        DEFAULT_RENDER_LAYOUT_INVERT,
        lambda raw, _ctx, _label: bool(raw),
        dump_scalar,
    ),
    FieldDescriptor(
        "transition_unit",
        DEFAULT_RENDER_LAYOUT_TRANSITION_UNIT,
        lambda raw, _ctx, label: parse_song_length_unit(raw, label),
        dump_scalar,
    ),
    FieldDescriptor(
        "transition",
        DEFAULT_RENDER_LAYOUT_TRANSITION,
        lambda raw, _ctx, label: float(require_non_negative_number(raw, label)),
        dump_scalar,
    ),
    FieldDescriptor(
        "seed",
        DEFAULT_RENDER_LAYOUT_SEED,
        _parse_split_seed,
        dump_scalar,
    ),
    FieldDescriptor(
        "split_blend_mode",
        DEFAULT_RENDER_LAYOUT_SPLIT_BLEND_MODE,
        _parse_split_blend_mode,
        dump_scalar,
    ),
    FieldDescriptor(
        "split_opacity_pct",
        DEFAULT_RENDER_LAYOUT_SPLIT_OPACITY_PCT,
        lambda raw, _ctx, _label: clamp_split_opacity_pct(int(float(raw))),
        dump_scalar,
    ),
    FieldDescriptor(
        "washout_guards",
        DEFAULT_RENDER_LAYOUT_WASHOUT_GUARDS,
        lambda raw, _ctx, _label: bool(raw),
        dump_scalar,
    ),
    HIGHLIGHT_ROLLOFF_SECTION,
    CHROMA_BOOST_SECTION,
    VISUAL_LIMITER_SECTION,
)


def _build_render_layout_config(parsed: dict[str, Any]) -> Any:
    from cleave.config import RenderLayoutConfig

    # The transition's steps depend on its unit, so it is clamped once both are read.
    parsed["transition"] = clamp_layout_transition(
        parsed["transition"], parsed["transition_unit"]
    )
    return RenderLayoutConfig(**parsed)


def parse_render_layout_section(layout_map: dict[str, Any]) -> Any:
    parsed = parse_section_fields(
        layout_map,
        RENDER_LAYOUT_FIELDS,
        ParseCtx(),
        "render.layout",
    )
    if layout_map.get("density") is None:
        parsed["density"] = default_split_density(parsed["pattern"])
    return _build_render_layout_config(parsed)


def layout_persist_values(ctx: PersistCtx) -> dict[str, Any]:
    runtime = ctx.session.layout
    return {
        "mode": runtime.mode,
        "locked": runtime.locked,
        "pattern": runtime.pattern,
        "density": runtime.density,
        "feather_pct": runtime.feather_pct,
        "invert": runtime.invert,
        "transition_unit": runtime.transition_unit,
        "transition": runtime.transition,
        "seed": runtime.seed,
        "split_blend_mode": runtime.split_blend_mode,
        "split_opacity_pct": runtime.split_opacity_pct,
        "washout_guards": runtime.washout_guards,
        "highlight_rolloff": {
            "enabled": runtime.highlight_rolloff.enabled,
            "mode": runtime.highlight_rolloff.mode,
            "curve": runtime.highlight_rolloff.curve,
            "threshold_pct": runtime.highlight_rolloff.threshold_pct,
            "ceiling_pct": runtime.highlight_rolloff.ceiling_pct,
            "strength_pct": runtime.highlight_rolloff.strength_pct,
            "softness_pct": runtime.highlight_rolloff.softness_pct,
        },
        "chroma_boost": {
            "enabled": runtime.chroma_boost.enabled,
            "mode": runtime.chroma_boost.mode,
            "variant": runtime.chroma_boost.variant,
            "amount_pct": runtime.chroma_boost.amount_pct,
        },
        "limiter": {
            "enabled": runtime.limiter.enabled,
            "threshold": runtime.limiter.threshold,
            "ratio": runtime.limiter.ratio,
            "release": runtime.limiter.release,
        },
    }


def default_render_layout_runtime_values() -> dict[str, Any]:
    return {
        "mode": DEFAULT_RENDER_LAYOUT_MODE,
        "pattern": DEFAULT_RENDER_LAYOUT_PATTERN,
        "density": default_split_density(DEFAULT_RENDER_LAYOUT_PATTERN),
        "feather_pct": DEFAULT_RENDER_LAYOUT_FEATHER_PCT,
        "invert": DEFAULT_RENDER_LAYOUT_INVERT,
        "transition_unit": DEFAULT_RENDER_LAYOUT_TRANSITION_UNIT,
        "transition": DEFAULT_RENDER_LAYOUT_TRANSITION,
        "seed": DEFAULT_RENDER_LAYOUT_SEED,
        "split_blend_mode": DEFAULT_RENDER_LAYOUT_SPLIT_BLEND_MODE,
        "split_opacity_pct": DEFAULT_RENDER_LAYOUT_SPLIT_OPACITY_PCT,
        "locked": DEFAULT_RENDER_LAYOUT_LOCKED,
        "washout_guards": DEFAULT_RENDER_LAYOUT_WASHOUT_GUARDS,
        "highlight_rolloff": default_highlight_rolloff_runtime_values(),
        "chroma_boost": default_chroma_boost_runtime_values(),
        "limiter": default_visual_limiter_runtime_values(),
    }
