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

BloomBlend = Literal["screen", "add"]

BLOOM_BLENDS: tuple[BloomBlend, ...] = ("screen", "add")

BLOOM_BLEND_HELP_ENTRIES: tuple[tuple[BloomBlend, str], ...] = (
    ("screen", "the glow lightens without burning bright areas to white."),
    ("add", "the glow adds straight on: hotter, and bright areas can clip."),
)

# Bloom is off in a new project. Milkdrop frames are often bright already, so
# the threshold starts high enough that only highlights glow, and screen keeps
# the glow from burning them out.
DEFAULT_BLOOM_ENABLED = False
DEFAULT_BLOOM_THRESHOLD_PCT = 60
DEFAULT_BLOOM_RADIUS_PCT = 3.0
DEFAULT_BLOOM_STRENGTH_PCT = 50
DEFAULT_BLOOM_BLEND: BloomBlend = "screen"

BLOOM_THRESHOLD_PCT_MAX = 100
# Radius is a share of the frame height, so the glow looks the same in a
# small preview and a 4K render.
BLOOM_RADIUS_PCT_MIN = 0.5
BLOOM_RADIUS_PCT_MAX = 10.0
BLOOM_STRENGTH_PCT_MAX = 200


def clamp_bloom_threshold_pct(value: int) -> int:
    return max(0, min(BLOOM_THRESHOLD_PCT_MAX, int(value)))


def clamp_bloom_radius_pct(value: float) -> float:
    clamped = max(BLOOM_RADIUS_PCT_MIN, min(BLOOM_RADIUS_PCT_MAX, float(value)))
    return round(clamped, 1)


def clamp_bloom_strength_pct(value: int) -> int:
    return max(0, min(BLOOM_STRENGTH_PCT_MAX, int(value)))


MirrorMode = Literal["horizontal", "vertical", "quad", "kaleidoscope"]

MIRROR_MODES: tuple[MirrorMode, ...] = ("horizontal", "vertical", "quad", "kaleidoscope")

MIRROR_MODE_HELP_ENTRIES: tuple[tuple[MirrorMode, str], ...] = (
    ("horizontal", "the left half mirrored onto the right."),
    ("vertical", "the top half mirrored onto the bottom."),
    ("quad", "the top-left quarter mirrored into all four corners."),
    ("kaleidoscope", "a wedge from the centre repeated around it, like a kaleidoscope."),
)

# Mirror is off in a new project. Many Milkdrop presets radiate from the
# centre, so the kaleidoscope folds around the frame centre, and six
# segments read as a kaleidoscope without shrinking each wedge to a sliver.
DEFAULT_MIRROR_ENABLED = False
DEFAULT_MIRROR_MODE: MirrorMode = "horizontal"
DEFAULT_MIRROR_FLIP = False
DEFAULT_MIRROR_SEGMENTS = 6
DEFAULT_MIRROR_ROTATION_DEG = 0
DEFAULT_MIRROR_SPIN_DEG_PER_SEC = 0
DEFAULT_MIRROR_ZOOM_PCT = 100

MIRROR_SEGMENTS_MIN = 2
MIRROR_SEGMENTS_MAX = 16
MIRROR_ROTATION_DEG_MAX = 359
MIRROR_SPIN_DEG_PER_SEC_MAX = 90
MIRROR_ZOOM_PCT_MIN = 50
MIRROR_ZOOM_PCT_MAX = 200


def clamp_mirror_segments(value: int) -> int:
    return max(MIRROR_SEGMENTS_MIN, min(MIRROR_SEGMENTS_MAX, int(value)))


def clamp_mirror_rotation_deg(value: int) -> int:
    """Rotation wraps round the circle: 360 is 0, -1 is 359."""
    return int(value) % 360


def clamp_mirror_spin_deg_per_sec(value: int) -> int:
    limit = MIRROR_SPIN_DEG_PER_SEC_MAX
    return max(-limit, min(limit, int(value)))


def clamp_mirror_zoom_pct(value: int) -> int:
    return max(MIRROR_ZOOM_PCT_MIN, min(MIRROR_ZOOM_PCT_MAX, int(value)))


# Colour is off in a new project, and every setting starts neutral, so
# switching it on changes nothing until a setting moves. Milkdrop frames are
# mostly black with saturated neon, so brightness scales the picture (black
# stays black) rather than lifting it, and each setting spans a range that
# stays usable on a preset rather than one that blows it out.
DEFAULT_COLOUR_ENABLED = False
DEFAULT_COLOUR_BRIGHTNESS_PCT = 0
DEFAULT_COLOUR_CONTRAST_PCT = 0
DEFAULT_COLOUR_SATURATION_PCT = 100
DEFAULT_COLOUR_HUE_DEG = 0
DEFAULT_COLOUR_TEMPERATURE_PCT = 0
DEFAULT_COLOUR_SHADOWS_PCT = 0
DEFAULT_COLOUR_MIDTONES_PCT = 0
DEFAULT_COLOUR_HIGHLIGHTS_PCT = 0

# Brightness, contrast, temperature, shadows, midtones, and highlights run
# from -100% to +100% around 0.
COLOUR_SIGNED_PCT_MAX = 100
COLOUR_SATURATION_PCT_MAX = 200
COLOUR_HUE_DEG_MAX = 180


def clamp_colour_signed_pct(value: int) -> int:
    limit = COLOUR_SIGNED_PCT_MAX
    return max(-limit, min(limit, int(value)))


def clamp_colour_saturation_pct(value: int) -> int:
    return max(0, min(COLOUR_SATURATION_PCT_MAX, int(value)))


def clamp_colour_hue_deg(value: int) -> int:
    limit = COLOUR_HUE_DEG_MAX
    return max(-limit, min(limit, int(value)))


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


def parse_enabled(raw: Any, _ctx: ParseCtx, _label: str) -> bool:
    return bool(raw)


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

def _parse_bloom_blend(value: Any, _ctx: ParseCtx, label: str) -> BloomBlend:
    if not isinstance(value, str) or value not in BLOOM_BLENDS:
        allowed = ", ".join(f"'{blend}'" for blend in BLOOM_BLENDS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value  # type: ignore[return-value]


def _parse_whole_pct(raw: Any, _ctx: ParseCtx, label: str) -> int:
    return int(float(require_non_negative_number(raw, label)))


def _build_bloom_config(parsed: dict[str, Any]) -> Any:
    from cleave.config import BloomConfig

    return BloomConfig(
        enabled=parsed["enabled"],
        threshold_pct=clamp_bloom_threshold_pct(parsed["threshold_pct"]),
        radius_pct=clamp_bloom_radius_pct(parsed["radius_pct"]),
        strength_pct=clamp_bloom_strength_pct(parsed["strength_pct"]),
        blend=parsed["blend"],
    )


BLOOM_SECTION = SectionDescriptor(
    yaml_key="bloom",
    fields=(
        FieldDescriptor("enabled", DEFAULT_BLOOM_ENABLED, parse_enabled, dump_scalar),
        FieldDescriptor(
            "threshold_pct", DEFAULT_BLOOM_THRESHOLD_PCT, _parse_whole_pct, dump_scalar
        ),
        FieldDescriptor(
            "radius_pct",
            DEFAULT_BLOOM_RADIUS_PCT,
            lambda raw, _ctx, label: float(require_non_negative_number(raw, label)),
            dump_scalar,
        ),
        FieldDescriptor(
            "strength_pct", DEFAULT_BLOOM_STRENGTH_PCT, _parse_whole_pct, dump_scalar
        ),
        FieldDescriptor("blend", DEFAULT_BLOOM_BLEND, _parse_bloom_blend, dump_scalar),
    ),
    build=_build_bloom_config,
    optional=True,
    default_factory=lambda: _build_bloom_config(default_bloom_runtime_values()),
)


def _parse_mirror_mode(value: Any, _ctx: ParseCtx, label: str) -> MirrorMode:
    if not isinstance(value, str) or value not in MIRROR_MODES:
        allowed = ", ".join(f"'{mode}'" for mode in MIRROR_MODES)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value  # type: ignore[return-value]


def _parse_whole_number(raw: Any, _ctx: ParseCtx, label: str) -> int:
    try:
        return int(float(raw))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a number") from exc


def _build_mirror_config(parsed: dict[str, Any]) -> Any:
    from cleave.config import MirrorConfig

    return MirrorConfig(
        enabled=parsed["enabled"],
        mode=parsed["mode"],
        flip=parsed["flip"],
        segments=clamp_mirror_segments(parsed["segments"]),
        rotation_deg=clamp_mirror_rotation_deg(parsed["rotation_deg"]),
        spin_deg_per_sec=clamp_mirror_spin_deg_per_sec(parsed["spin_deg_per_sec"]),
        zoom_pct=clamp_mirror_zoom_pct(parsed["zoom_pct"]),
    )


MIRROR_SECTION = SectionDescriptor(
    yaml_key="mirror",
    fields=(
        FieldDescriptor("enabled", DEFAULT_MIRROR_ENABLED, parse_enabled, dump_scalar),
        FieldDescriptor("mode", DEFAULT_MIRROR_MODE, _parse_mirror_mode, dump_scalar),
        FieldDescriptor("flip", DEFAULT_MIRROR_FLIP, parse_enabled, dump_scalar),
        FieldDescriptor(
            "segments", DEFAULT_MIRROR_SEGMENTS, _parse_whole_number, dump_scalar
        ),
        FieldDescriptor(
            "rotation_deg", DEFAULT_MIRROR_ROTATION_DEG, _parse_whole_number, dump_scalar
        ),
        FieldDescriptor(
            "spin_deg_per_sec",
            DEFAULT_MIRROR_SPIN_DEG_PER_SEC,
            _parse_whole_number,
            dump_scalar,
        ),
        FieldDescriptor(
            "zoom_pct", DEFAULT_MIRROR_ZOOM_PCT, _parse_whole_number, dump_scalar
        ),
    ),
    build=_build_mirror_config,
    optional=True,
    default_factory=lambda: _build_mirror_config(default_mirror_runtime_values()),
)


def _build_colour_config(parsed: dict[str, Any]) -> Any:
    from cleave.config import ColourConfig

    return ColourConfig(
        enabled=parsed["enabled"],
        brightness_pct=clamp_colour_signed_pct(parsed["brightness_pct"]),
        contrast_pct=clamp_colour_signed_pct(parsed["contrast_pct"]),
        saturation_pct=clamp_colour_saturation_pct(parsed["saturation_pct"]),
        hue_deg=clamp_colour_hue_deg(parsed["hue_deg"]),
        temperature_pct=clamp_colour_signed_pct(parsed["temperature_pct"]),
        shadows_pct=clamp_colour_signed_pct(parsed["shadows_pct"]),
        midtones_pct=clamp_colour_signed_pct(parsed["midtones_pct"]),
        highlights_pct=clamp_colour_signed_pct(parsed["highlights_pct"]),
    )


COLOUR_SECTION = SectionDescriptor(
    yaml_key="colour",
    fields=(
        FieldDescriptor("enabled", DEFAULT_COLOUR_ENABLED, parse_enabled, dump_scalar),
        FieldDescriptor("brightness_pct", DEFAULT_COLOUR_BRIGHTNESS_PCT, _parse_whole_number, dump_scalar),
        FieldDescriptor("contrast_pct", DEFAULT_COLOUR_CONTRAST_PCT, _parse_whole_number, dump_scalar),
        FieldDescriptor("saturation_pct", DEFAULT_COLOUR_SATURATION_PCT, _parse_whole_number, dump_scalar),
        FieldDescriptor("hue_deg", DEFAULT_COLOUR_HUE_DEG, _parse_whole_number, dump_scalar),
        FieldDescriptor("temperature_pct", DEFAULT_COLOUR_TEMPERATURE_PCT, _parse_whole_number, dump_scalar),
        FieldDescriptor("shadows_pct", DEFAULT_COLOUR_SHADOWS_PCT, _parse_whole_number, dump_scalar),
        FieldDescriptor("midtones_pct", DEFAULT_COLOUR_MIDTONES_PCT, _parse_whole_number, dump_scalar),
        FieldDescriptor("highlights_pct", DEFAULT_COLOUR_HIGHLIGHTS_PCT, _parse_whole_number, dump_scalar),
    ),
    build=_build_colour_config,
    optional=True,
    default_factory=lambda: _build_colour_config(default_colour_runtime_values()),
)

RENDER_POST_FX_FIELDS: tuple[SchemaField, ...] = (
    FieldDescriptor(
        "locked",
        DEFAULT_RENDER_POST_FX_LOCKED,
        lambda raw, _ctx, _label: bool(raw),
        dump_scalar,
    ),
    FADE_SECTION,
    BLOOM_SECTION,
    MIRROR_SECTION,
    COLOUR_SECTION,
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
        "bloom": {
            "enabled": runtime.bloom.enabled,
            "threshold_pct": runtime.bloom.threshold_pct,
            "radius_pct": runtime.bloom.radius_pct,
            "strength_pct": runtime.bloom.strength_pct,
            "blend": runtime.bloom.blend,
        },
        "mirror": {
            "enabled": runtime.mirror.enabled,
            "mode": runtime.mirror.mode,
            "flip": runtime.mirror.flip,
            "segments": runtime.mirror.segments,
            "rotation_deg": runtime.mirror.rotation_deg,
            "spin_deg_per_sec": runtime.mirror.spin_deg_per_sec,
            "zoom_pct": runtime.mirror.zoom_pct,
        },
        "colour": {
            "enabled": runtime.colour.enabled,
            "brightness_pct": runtime.colour.brightness_pct,
            "contrast_pct": runtime.colour.contrast_pct,
            "saturation_pct": runtime.colour.saturation_pct,
            "hue_deg": runtime.colour.hue_deg,
            "temperature_pct": runtime.colour.temperature_pct,
            "shadows_pct": runtime.colour.shadows_pct,
            "midtones_pct": runtime.colour.midtones_pct,
            "highlights_pct": runtime.colour.highlights_pct,
        },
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


def default_bloom_runtime_values() -> dict[str, Any]:
    return {
        "enabled": DEFAULT_BLOOM_ENABLED,
        "threshold_pct": DEFAULT_BLOOM_THRESHOLD_PCT,
        "radius_pct": DEFAULT_BLOOM_RADIUS_PCT,
        "strength_pct": DEFAULT_BLOOM_STRENGTH_PCT,
        "blend": DEFAULT_BLOOM_BLEND,
    }


def default_mirror_runtime_values() -> dict[str, Any]:
    return {
        "enabled": DEFAULT_MIRROR_ENABLED,
        "mode": DEFAULT_MIRROR_MODE,
        "flip": DEFAULT_MIRROR_FLIP,
        "segments": DEFAULT_MIRROR_SEGMENTS,
        "rotation_deg": DEFAULT_MIRROR_ROTATION_DEG,
        "spin_deg_per_sec": DEFAULT_MIRROR_SPIN_DEG_PER_SEC,
        "zoom_pct": DEFAULT_MIRROR_ZOOM_PCT,
    }


def default_colour_runtime_values() -> dict[str, Any]:
    return {
        "enabled": DEFAULT_COLOUR_ENABLED,
        "brightness_pct": DEFAULT_COLOUR_BRIGHTNESS_PCT,
        "contrast_pct": DEFAULT_COLOUR_CONTRAST_PCT,
        "saturation_pct": DEFAULT_COLOUR_SATURATION_PCT,
        "hue_deg": DEFAULT_COLOUR_HUE_DEG,
        "temperature_pct": DEFAULT_COLOUR_TEMPERATURE_PCT,
        "shadows_pct": DEFAULT_COLOUR_SHADOWS_PCT,
        "midtones_pct": DEFAULT_COLOUR_MIDTONES_PCT,
        "highlights_pct": DEFAULT_COLOUR_HIGHLIGHTS_PCT,
    }


def default_render_post_fx_runtime_values() -> dict[str, Any]:
    return {
        "fade": default_fade_runtime_values(),
        "bloom": default_bloom_runtime_values(),
        "mirror": default_mirror_runtime_values(),
        "colour": default_colour_runtime_values(),
        "locked": DEFAULT_RENDER_POST_FX_LOCKED,
    }
