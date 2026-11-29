"""Render post-FX YAML parse, serialize, and defaults."""

from __future__ import annotations

from typing import Any, Literal

from cleave.config_schema.descriptors import (
    FieldDescriptor,
    ParseCtx,
    PersistCtx,
    SchemaField,
    SectionDescriptor,
    dump_scalar,
    parse_section_fields,
    require_non_negative_number,
)

DEFAULT_RENDER_POST_FX_LOCKED = False

FadeCurve = Literal["linear", "smoothstep", "ease_out_cubic", "ease_out_expo"]

FADE_CURVES: tuple[FadeCurve, ...] = (
    "linear",
    "smoothstep",
    "ease_out_cubic",
    "ease_out_expo",
)

FADE_CURVE_HELP_ENTRIES: tuple[tuple[FadeCurve, str], ...] = (
    ("linear", "the same speed from start to end."),
    ("smoothstep", "starts and ends slowly."),
    ("ease_out_cubic", "starts fast, then slows down."),
    ("ease_out_expo", "starts faster, then slows down more."),
)

DEFAULT_FADE_ENABLED = True
DEFAULT_FADE_IN_START = 0.0
DEFAULT_FADE_IN_END = 30.0
DEFAULT_FADE_OUT_START = 4.0
DEFAULT_FADE_OUT_END = 0.0
DEFAULT_FADE_CURVE: FadeCurve = "smoothstep"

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


def clamp_fade_seconds(value: float) -> float:
    return max(0.0, float(value))


def clamp_fade_in_end(end: float, *, start: float) -> float:
    return max(clamp_fade_seconds(end), clamp_fade_seconds(start))


def clamp_fade_out_start(start: float, *, end: float) -> float:
    return max(clamp_fade_seconds(start), clamp_fade_seconds(end))


def reject_off_mode(value: object, label: str) -> None:
    # YAML reads a bare ``off`` as False.
    if value is False or value == "off":
        section = label.rsplit(".", 1)[0]
        raise ValueError(
            f"{label} has no 'off'; set {section}.enabled: false instead"
        )


def _parse_chroma_boost_apply_mode(
    value: object,
    _ctx: ParseCtx,
    label: str = "render.post_fx.chroma_boost.mode",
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
    label: str = "render.post_fx.chroma_boost.variant",
) -> ChromaBoostVariant:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in CHROMA_BOOST_VARIANTS:
        allowed = ", ".join(f"'{variant}'" for variant in CHROMA_BOOST_VARIANTS)
        raise ValueError(f"{label} must be one of {allowed}, got {value!r}")
    return value  # type: ignore[return-value]


def _parse_fade_curve(
    value: Any,
    ctx: ParseCtx,
    label: str = "render.post_fx.fade.type",
) -> FadeCurve:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in FADE_CURVES:
        allowed = ", ".join(f"'{curve}'" for curve in FADE_CURVES)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


def _build_chroma_boost_config(parsed: dict[str, Any]) -> Any:
    from cleave.config import ChromaBoostConfig

    return ChromaBoostConfig(
        enabled=parsed["enabled"],
        mode=parsed["mode"],
        variant=parsed["variant"],
        amount_pct=parsed["amount_pct"],
    )


def parse_enabled(raw: Any, _ctx: ParseCtx, _label: str) -> bool:
    return bool(raw)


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

def _fade_side_section(
    yaml_key: str,
    *,
    default_start: float,
    default_end: float,
    fade_in: bool,
) -> SectionDescriptor:
    def build(parsed: dict[str, Any]) -> Any:
        from cleave.config import FadeSideConfig

        if fade_in:
            start = clamp_fade_seconds(parsed["start"])
            end = clamp_fade_in_end(parsed["end"], start=start)
        else:
            end = clamp_fade_seconds(parsed["end"])
            start = clamp_fade_out_start(parsed["start"], end=end)
        return FadeSideConfig(start=start, end=end, type=parsed["type"])

    def default_factory() -> Any:
        return build(
            {
                "start": default_start,
                "end": default_end,
                "type": DEFAULT_FADE_CURVE,
            }
        )

    return SectionDescriptor(
        yaml_key=yaml_key,
        fields=(
            FieldDescriptor(
                "start",
                default_start,
                lambda raw, ctx, label: float(require_non_negative_number(raw, label)),
                dump_scalar,
            ),
            FieldDescriptor(
                "end",
                default_end,
                lambda raw, ctx, label: float(require_non_negative_number(raw, label)),
                dump_scalar,
            ),
            FieldDescriptor(
                "type",
                DEFAULT_FADE_CURVE,
                _parse_fade_curve,
                dump_scalar,
            ),
        ),
        build=build,
        optional=True,
        default_factory=default_factory,
    )


FADE_IN_SECTION = _fade_side_section(
    "fade_in",
    default_start=DEFAULT_FADE_IN_START,
    default_end=DEFAULT_FADE_IN_END,
    fade_in=True,
)
FADE_OUT_SECTION = _fade_side_section(
    "fade_out",
    default_start=DEFAULT_FADE_OUT_START,
    default_end=DEFAULT_FADE_OUT_END,
    fade_in=False,
)


def _build_fade_config(parsed: dict[str, Any]) -> Any:
    from cleave.config import FadeConfig

    return FadeConfig(
        enabled=parsed["enabled"],
        fade_in=parsed["fade_in"],
        fade_out=parsed["fade_out"],
    )


def _default_fade_config() -> Any:
    fade_in_factory = FADE_IN_SECTION.default_factory
    fade_out_factory = FADE_OUT_SECTION.default_factory
    if fade_in_factory is None or fade_out_factory is None:
        raise RuntimeError("fade side sections require default_factory")
    return _build_fade_config(
        {
            "enabled": DEFAULT_FADE_ENABLED,
            "fade_in": fade_in_factory(),
            "fade_out": fade_out_factory(),
        }
    )


FADE_SECTION = SectionDescriptor(
    yaml_key="fade",
    fields=(
        FieldDescriptor(
            "enabled",
            DEFAULT_FADE_ENABLED,
            parse_enabled,
            dump_scalar,
        ),
        FADE_IN_SECTION,
        FADE_OUT_SECTION,
    ),
    build=_build_fade_config,
    optional=True,
    default_factory=_default_fade_config,
)

RENDER_POST_FX_FIELDS: tuple[SchemaField, ...] = (
    FieldDescriptor(
        "locked",
        DEFAULT_RENDER_POST_FX_LOCKED,
        lambda raw, _ctx, _label: bool(raw),
        dump_scalar,
    ),
    FADE_SECTION,
    CHROMA_BOOST_SECTION,
)


def _build_render_post_fx_config(parsed: dict[str, Any]) -> Any:
    from cleave.config import RenderPostFxConfig

    return RenderPostFxConfig(**parsed)


def parse_render_post_fx_section(post_fx_map: dict[str, Any]) -> Any:
    parsed = parse_section_fields(
        post_fx_map,
        RENDER_POST_FX_FIELDS,
        ParseCtx(),
        "render.post_fx",
    )
    return _build_render_post_fx_config(parsed)


def post_fx_persist_values(ctx: PersistCtx) -> dict[str, Any]:
    runtime = ctx.session.post_fx
    return {
        "locked": runtime.locked,
        "fade": {
            "enabled": runtime.fade.enabled,
            "fade_in": {
                "start": runtime.fade.fade_in.start,
                "end": runtime.fade.fade_in.end,
                "type": runtime.fade.fade_in.type,
            },
            "fade_out": {
                "start": runtime.fade.fade_out.start,
                "end": runtime.fade.fade_out.end,
                "type": runtime.fade.fade_out.type,
            },
        },
        "chroma_boost": {
            "enabled": runtime.chroma_boost.enabled,
            "mode": runtime.chroma_boost.mode,
            "variant": runtime.chroma_boost.variant,
            "amount_pct": runtime.chroma_boost.amount_pct,
        },
    }


def default_chroma_boost_runtime_values() -> dict[str, Any]:
    return {
        "enabled": DEFAULT_CHROMA_BOOST_ENABLED,
        "mode": DEFAULT_CHROMA_BOOST_APPLY_MODE,
        "variant": DEFAULT_CHROMA_BOOST_VARIANT,
        "amount_pct": DEFAULT_CHROMA_BOOST_AMOUNT_PCT,
    }


def default_fade_side_runtime_values(start: float, end: float) -> dict[str, Any]:
    return {
        "start": start,
        "end": end,
        "type": DEFAULT_FADE_CURVE,
    }


def default_fade_runtime_values() -> dict[str, Any]:
    return {
        "enabled": DEFAULT_FADE_ENABLED,
        "fade_in": default_fade_side_runtime_values(
            DEFAULT_FADE_IN_START, DEFAULT_FADE_IN_END
        ),
        "fade_out": default_fade_side_runtime_values(
            DEFAULT_FADE_OUT_START, DEFAULT_FADE_OUT_END
        ),
    }


def default_render_post_fx_runtime_values() -> dict[str, Any]:
    return {
        "fade": default_fade_runtime_values(),
        "chroma_boost": default_chroma_boost_runtime_values(),
        "locked": DEFAULT_RENDER_POST_FX_LOCKED,
    }
