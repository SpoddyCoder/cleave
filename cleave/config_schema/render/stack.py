"""Stack-only render settings: highlight rolloff, chroma boost, and the visual limiter.

All three live under ``render.layout``. They act only while the layout is
stack; under split each pixel is a weighted mix of at most the brightest
layer, so nothing piles up to clip, crowd, or wash out.
"""

from __future__ import annotations

from typing import Any, Literal

from cleave.config_schema.descriptors import (
    FieldDescriptor,
    ParseCtx,
    SectionDescriptor,
    dump_scalar,
    require_non_negative_number,
)
from cleave.config_schema.render.post_fx import parse_enabled, reject_off_mode

DEFAULT_HIGHLIGHT_ROLLOFF_ENABLED = True

HighlightRolloffApplyMode = Literal["per_layer", "composite"]

HIGHLIGHT_ROLLOFF_APPLY_MODES: tuple[HighlightRolloffApplyMode, ...] = (
    "per_layer",
    "composite",
)

HIGHLIGHT_ROLLOFF_APPLY_MODE_HELP_ENTRIES: tuple[
    tuple[HighlightRolloffApplyMode, str], ...
] = (
    ("per_layer", "on each layer, before the layers are combined."),
    ("composite", "once, after the layers are combined (default)."),
)

DEFAULT_HIGHLIGHT_ROLLOFF_APPLY_MODE: HighlightRolloffApplyMode = "composite"

HighlightRolloffCurve = Literal["rolloff", "smoothstep", "aces_fit"]

HIGHLIGHT_ROLLOFF_CURVES: tuple[HighlightRolloffCurve, ...] = (
    "rolloff",
    "smoothstep",
    "aces_fit",
)

HIGHLIGHT_ROLLOFF_CURVE_HELP_ENTRIES: tuple[tuple[HighlightRolloffCurve, str], ...] = (
    ("rolloff", "smooth, film-like rolloff."),
    ("smoothstep", "gradual S-curve up to the ceiling."),
    ("aces_fit", "ACES film tone curve, scaled to the ceiling."),
)

DEFAULT_HIGHLIGHT_ROLLOFF_CURVE: HighlightRolloffCurve = "rolloff"

DEFAULT_HIGHLIGHT_ROLLOFF_THRESHOLD_PCT = 78
DEFAULT_HIGHLIGHT_ROLLOFF_CEILING_PCT = 65
DEFAULT_HIGHLIGHT_ROLLOFF_STRENGTH_PCT = 70
DEFAULT_HIGHLIGHT_ROLLOFF_SOFTNESS_PCT = 40
DEFAULT_HIGHLIGHT_ROLLOFF_DESATURATION_PCT = 30


DEFAULT_CHROMA_BOOST_ENABLED = False

ChromaBoostApplyMode = Literal["per_layer", "composite"]

CHROMA_BOOST_APPLY_MODES: tuple[ChromaBoostApplyMode, ...] = (
    "per_layer",
    "composite",
)

CHROMA_BOOST_APPLY_MODE_HELP_ENTRIES: tuple[
    tuple[ChromaBoostApplyMode, str], ...
] = (
    ("per_layer", "on each layer, before the layers are combined."),
    ("composite", "once, after the layers are combined (default)."),
)

DEFAULT_CHROMA_BOOST_APPLY_MODE: ChromaBoostApplyMode = "composite"

ChromaBoostVariant = Literal["saturation", "vibrance"]

CHROMA_BOOST_VARIANTS: tuple[ChromaBoostVariant, ...] = (
    "saturation",
    "vibrance",
)

CHROMA_BOOST_VARIANT_HELP_ENTRIES: tuple[tuple[ChromaBoostVariant, str], ...] = (
    ("saturation", "boosts all colours by the same amount."),
    ("vibrance", "boosts dull colours more than strong colours."),
)

DEFAULT_CHROMA_BOOST_VARIANT: ChromaBoostVariant = "vibrance"

DEFAULT_CHROMA_BOOST_AMOUNT_PCT = 25

CHROMA_BOOST_AMOUNT_PCT_MIN = 0
CHROMA_BOOST_AMOUNT_PCT_MAX = 100


def clamp_chroma_boost_amount_pct(value: int) -> int:
    return max(
        CHROMA_BOOST_AMOUNT_PCT_MIN,
        min(CHROMA_BOOST_AMOUNT_PCT_MAX, int(value)),
    )


DEFAULT_VISUAL_LIMITER_ENABLED = True
# The threshold is a washout share (``cleave.washout``): how much of the frame
# may turn bright and grey before the limiter dims the layers. Below the
# Mixer's washout lamp (a quarter of the frame), so the limiter acts first.
DEFAULT_VISUAL_LIMITER_THRESHOLD = 0.20
DEFAULT_VISUAL_LIMITER_RATIO = 3.0
DEFAULT_VISUAL_LIMITER_RELEASE = 0.45
VISUAL_LIMITER_THRESHOLD_MIN = 0.05
VISUAL_LIMITER_THRESHOLD_MAX = 0.60
VISUAL_LIMITER_THRESHOLD_STEP = 0.01
VISUAL_LIMITER_RATIO_MIN = 1.5
VISUAL_LIMITER_RATIO_MAX = 8.0
VISUAL_LIMITER_RATIO_STEP = 0.5
VISUAL_LIMITER_RELEASE_MIN = 0.2
VISUAL_LIMITER_RELEASE_MAX = 3.0
VISUAL_LIMITER_RELEASE_STEP = 0.1

HIGHLIGHT_ROLLOFF_THRESHOLD_PCT_MIN = 0
HIGHLIGHT_ROLLOFF_THRESHOLD_PCT_MAX = 95
HIGHLIGHT_ROLLOFF_STRENGTH_PCT_MAX = 200


def clamp_highlight_rolloff_threshold_pct(value: int) -> int:
    return max(
        HIGHLIGHT_ROLLOFF_THRESHOLD_PCT_MIN,
        min(HIGHLIGHT_ROLLOFF_THRESHOLD_PCT_MAX, int(value)),
    )


def clamp_highlight_rolloff_ceiling_pct(
    value: int, *, threshold_pct: int | None = None
) -> int:
    clamped = max(0, min(100, int(value)))
    if threshold_pct is not None:
        clamped = min(clamped, int(threshold_pct))
    return clamped


def clamp_highlight_rolloff_strength_pct(value: int) -> int:
    return max(0, min(HIGHLIGHT_ROLLOFF_STRENGTH_PCT_MAX, int(value)))


def clamp_highlight_rolloff_softness_pct(value: int) -> int:
    return max(0, min(100, int(value)))


def clamp_highlight_rolloff_desaturation_pct(value: int) -> int:
    return max(0, min(100, int(value)))



def clamp_visual_limiter_threshold(value: float) -> float:
    return max(
        VISUAL_LIMITER_THRESHOLD_MIN,
        min(VISUAL_LIMITER_THRESHOLD_MAX, float(value)),
    )


def clamp_visual_limiter_ratio(value: float) -> float:
    return max(
        VISUAL_LIMITER_RATIO_MIN,
        min(VISUAL_LIMITER_RATIO_MAX, float(value)),
    )


def clamp_visual_limiter_release(value: float) -> float:
    return max(
        VISUAL_LIMITER_RELEASE_MIN,
        min(VISUAL_LIMITER_RELEASE_MAX, float(value)),
    )



def _parse_highlight_rolloff_apply_mode(
    value: Any,
    ctx: ParseCtx,
    label: str = "render.layout.highlight_rolloff.mode",
) -> HighlightRolloffApplyMode:
    reject_off_mode(value, label)
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in HIGHLIGHT_ROLLOFF_APPLY_MODES:
        allowed = ", ".join(f"'{mode}'" for mode in HIGHLIGHT_ROLLOFF_APPLY_MODES)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value



def _parse_highlight_rolloff_curve(
    value: Any,
    ctx: ParseCtx,
    label: str = "render.layout.highlight_rolloff.curve",
) -> HighlightRolloffCurve:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in HIGHLIGHT_ROLLOFF_CURVES:
        allowed = ", ".join(f"'{curve}'" for curve in HIGHLIGHT_ROLLOFF_CURVES)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value



def _build_highlight_rolloff_config(parsed: dict[str, Any]) -> Any:
    from cleave.config import HighlightRolloffConfig

    threshold_pct = parsed["threshold_pct"]
    return HighlightRolloffConfig(
        enabled=parsed["enabled"],
        mode=parsed["mode"],
        curve=parsed["curve"],
        threshold_pct=threshold_pct,
        ceiling_pct=clamp_highlight_rolloff_ceiling_pct(
            parsed["ceiling_pct"], threshold_pct=threshold_pct
        ),
        strength_pct=parsed["strength_pct"],
        softness_pct=parsed["softness_pct"],
        desaturation_pct=parsed["desaturation_pct"],
    )



def _parse_chroma_boost_apply_mode(
    value: object,
    _ctx: ParseCtx,
    label: str = "render.layout.chroma_boost.mode",
) -> ChromaBoostApplyMode:
    reject_off_mode(value, label)
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in CHROMA_BOOST_APPLY_MODES:
        allowed = ", ".join(f"'{mode}'" for mode in CHROMA_BOOST_APPLY_MODES)
        raise ValueError(f"{label} must be one of {allowed}, got {value!r}")
    return value  # type: ignore[return-value]


def _parse_chroma_boost_variant(
    value: object,
    _ctx: ParseCtx,
    label: str = "render.layout.chroma_boost.variant",
) -> ChromaBoostVariant:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in CHROMA_BOOST_VARIANTS:
        allowed = ", ".join(f"'{variant}'" for variant in CHROMA_BOOST_VARIANTS)
        raise ValueError(f"{label} must be one of {allowed}, got {value!r}")
    return value  # type: ignore[return-value]


def _build_chroma_boost_config(parsed: dict[str, Any]) -> Any:
    from cleave.config import ChromaBoostConfig

    return ChromaBoostConfig(
        enabled=parsed["enabled"],
        mode=parsed["mode"],
        variant=parsed["variant"],
        amount_pct=parsed["amount_pct"],
    )


CHROMA_BOOST_SECTION = SectionDescriptor(
    yaml_key="chroma_boost",
    fields=(
        FieldDescriptor(
            "enabled",
            DEFAULT_CHROMA_BOOST_ENABLED,
            parse_enabled,
            dump_scalar,
        ),
        FieldDescriptor(
            "mode",
            DEFAULT_CHROMA_BOOST_APPLY_MODE,
            _parse_chroma_boost_apply_mode,
            dump_scalar,
        ),
        FieldDescriptor(
            "variant",
            DEFAULT_CHROMA_BOOST_VARIANT,
            _parse_chroma_boost_variant,
            dump_scalar,
        ),
        FieldDescriptor(
            "amount_pct",
            DEFAULT_CHROMA_BOOST_AMOUNT_PCT,
            lambda raw, _ctx, _label: clamp_chroma_boost_amount_pct(int(float(raw))),
            dump_scalar,
        ),
    ),
    build=_build_chroma_boost_config,
    optional=True,
    default_factory=lambda: _build_chroma_boost_config(
        {
            "enabled": DEFAULT_CHROMA_BOOST_ENABLED,
            "mode": DEFAULT_CHROMA_BOOST_APPLY_MODE,
            "variant": DEFAULT_CHROMA_BOOST_VARIANT,
            "amount_pct": DEFAULT_CHROMA_BOOST_AMOUNT_PCT,
        }
    ),
)


def _parse_visual_limiter_threshold(raw: Any, _ctx: ParseCtx, label: str) -> float:
    return clamp_visual_limiter_threshold(
        float(require_non_negative_number(raw, label))
    )


def _parse_visual_limiter_ratio(raw: Any, _ctx: ParseCtx, label: str) -> float:
    return clamp_visual_limiter_ratio(float(require_non_negative_number(raw, label)))


def _parse_visual_limiter_release(raw: Any, _ctx: ParseCtx, label: str) -> float:
    return clamp_visual_limiter_release(
        float(require_non_negative_number(raw, label))
    )


def _build_visual_limiter_config(parsed: dict[str, Any]) -> Any:
    from cleave.config import VisualLimiterConfig

    return VisualLimiterConfig(
        enabled=parsed["enabled"],
        threshold=parsed["threshold"],
        ratio=parsed["ratio"],
        release=parsed["release"],
    )


def _default_visual_limiter_config() -> Any:
    return _build_visual_limiter_config(
        {
            "enabled": DEFAULT_VISUAL_LIMITER_ENABLED,
            "threshold": DEFAULT_VISUAL_LIMITER_THRESHOLD,
            "ratio": DEFAULT_VISUAL_LIMITER_RATIO,
            "release": DEFAULT_VISUAL_LIMITER_RELEASE,
        }
    )


VISUAL_LIMITER_SECTION = SectionDescriptor(
    yaml_key="limiter",
    fields=(
        FieldDescriptor(
            "enabled",
            DEFAULT_VISUAL_LIMITER_ENABLED,
            parse_enabled,
            dump_scalar,
        ),
        FieldDescriptor(
            "threshold",
            DEFAULT_VISUAL_LIMITER_THRESHOLD,
            _parse_visual_limiter_threshold,
            dump_scalar,
        ),
        FieldDescriptor(
            "ratio",
            DEFAULT_VISUAL_LIMITER_RATIO,
            _parse_visual_limiter_ratio,
            dump_scalar,
        ),
        FieldDescriptor(
            "release",
            DEFAULT_VISUAL_LIMITER_RELEASE,
            _parse_visual_limiter_release,
            dump_scalar,
        ),
    ),
    build=_build_visual_limiter_config,
    optional=True,
    default_factory=_default_visual_limiter_config,
)


HIGHLIGHT_ROLLOFF_SECTION = SectionDescriptor(
    yaml_key="highlight_rolloff",
    fields=(
        FieldDescriptor(
            "enabled",
            DEFAULT_HIGHLIGHT_ROLLOFF_ENABLED,
            parse_enabled,
            dump_scalar,
        ),
        FieldDescriptor(
            "mode",
            DEFAULT_HIGHLIGHT_ROLLOFF_APPLY_MODE,
            _parse_highlight_rolloff_apply_mode,
            dump_scalar,
        ),
        FieldDescriptor(
            "curve",
            DEFAULT_HIGHLIGHT_ROLLOFF_CURVE,
            _parse_highlight_rolloff_curve,
            dump_scalar,
        ),
        FieldDescriptor(
            "threshold_pct",
            DEFAULT_HIGHLIGHT_ROLLOFF_THRESHOLD_PCT,
            lambda raw, _ctx, _label: clamp_highlight_rolloff_threshold_pct(
                int(float(raw))
            ),
            dump_scalar,
        ),
        FieldDescriptor(
            "ceiling_pct",
            DEFAULT_HIGHLIGHT_ROLLOFF_CEILING_PCT,
            lambda raw, _ctx, _label: clamp_highlight_rolloff_ceiling_pct(
                int(float(raw))
            ),
            dump_scalar,
        ),
        FieldDescriptor(
            "strength_pct",
            DEFAULT_HIGHLIGHT_ROLLOFF_STRENGTH_PCT,
            lambda raw, _ctx, _label: clamp_highlight_rolloff_strength_pct(
                int(float(raw))
            ),
            dump_scalar,
        ),
        FieldDescriptor(
            "softness_pct",
            DEFAULT_HIGHLIGHT_ROLLOFF_SOFTNESS_PCT,
            lambda raw, _ctx, _label: clamp_highlight_rolloff_softness_pct(
                int(float(raw))
            ),
            dump_scalar,
        ),
        FieldDescriptor(
            "desaturation_pct",
            DEFAULT_HIGHLIGHT_ROLLOFF_DESATURATION_PCT,
            lambda raw, _ctx, _label: clamp_highlight_rolloff_desaturation_pct(
                int(float(raw))
            ),
            dump_scalar,
        ),
    ),
    build=_build_highlight_rolloff_config,
    optional=True,
    default_factory=lambda: _build_highlight_rolloff_config(
        {
            "enabled": DEFAULT_HIGHLIGHT_ROLLOFF_ENABLED,
            "mode": DEFAULT_HIGHLIGHT_ROLLOFF_APPLY_MODE,
            "curve": DEFAULT_HIGHLIGHT_ROLLOFF_CURVE,
            "threshold_pct": DEFAULT_HIGHLIGHT_ROLLOFF_THRESHOLD_PCT,
            "ceiling_pct": DEFAULT_HIGHLIGHT_ROLLOFF_CEILING_PCT,
            "strength_pct": DEFAULT_HIGHLIGHT_ROLLOFF_STRENGTH_PCT,
            "softness_pct": DEFAULT_HIGHLIGHT_ROLLOFF_SOFTNESS_PCT,
            "desaturation_pct": DEFAULT_HIGHLIGHT_ROLLOFF_DESATURATION_PCT,
        }
    ),
)


def default_highlight_rolloff_runtime_values() -> dict[str, Any]:
    return {
        "enabled": DEFAULT_HIGHLIGHT_ROLLOFF_ENABLED,
        "mode": DEFAULT_HIGHLIGHT_ROLLOFF_APPLY_MODE,
        "curve": DEFAULT_HIGHLIGHT_ROLLOFF_CURVE,
        "threshold_pct": DEFAULT_HIGHLIGHT_ROLLOFF_THRESHOLD_PCT,
        "ceiling_pct": DEFAULT_HIGHLIGHT_ROLLOFF_CEILING_PCT,
        "strength_pct": DEFAULT_HIGHLIGHT_ROLLOFF_STRENGTH_PCT,
        "softness_pct": DEFAULT_HIGHLIGHT_ROLLOFF_SOFTNESS_PCT,
        "desaturation_pct": DEFAULT_HIGHLIGHT_ROLLOFF_DESATURATION_PCT,
    }




def default_visual_limiter_runtime_values() -> dict[str, Any]:
    return {
        "enabled": DEFAULT_VISUAL_LIMITER_ENABLED,
        "threshold": DEFAULT_VISUAL_LIMITER_THRESHOLD,
        "ratio": DEFAULT_VISUAL_LIMITER_RATIO,
        "release": DEFAULT_VISUAL_LIMITER_RELEASE,
    }


def default_chroma_boost_runtime_values() -> dict[str, Any]:
    return {
        "enabled": DEFAULT_CHROMA_BOOST_ENABLED,
        "mode": DEFAULT_CHROMA_BOOST_APPLY_MODE,
        "variant": DEFAULT_CHROMA_BOOST_VARIANT,
        "amount_pct": DEFAULT_CHROMA_BOOST_AMOUNT_PCT,
    }
