"""Render YAML parse, serialize, and defaults (overlays, post-FX, layout)."""

from __future__ import annotations

from typing import Any

from cleave.config_schema.descriptors import PersistCtx, as_mapping, dump_section_fields
from cleave.config_schema.render.overlays import (
    DEFAULT_RENDER_OVERLAY_ANIMATION_TYPE,
    DEFAULT_RENDER_OVERLAY_APPEAR_AT,
    DEFAULT_RENDER_OVERLAY_BACKGROUND_COLOUR,
    DEFAULT_RENDER_OVERLAY_BACKGROUND_MARGIN,
    DEFAULT_RENDER_OVERLAY_BACKGROUND_OPACITY,
    DEFAULT_RENDER_OVERLAY_BACKGROUND_PADDING,
    DEFAULT_RENDER_OVERLAY_BODY,
    DEFAULT_RENDER_OVERLAY_BODY_FONT_SIZE,
    DEFAULT_RENDER_OVERLAY_BORDER_COLOUR,
    DEFAULT_RENDER_OVERLAY_BORDER_WIDTH,
    DEFAULT_RENDER_OVERLAY_CARD_ENABLED,
    DEFAULT_RENDER_OVERLAY_ENDS_AT,
    DEFAULT_RENDER_OVERLAY_DISPLAY_TIME,
    DEFAULT_RENDER_OVERLAY_FONT,
    DEFAULT_RENDER_OVERLAY_POSITION,
    DEFAULT_RENDER_OVERLAY_SLIDE_DIRECTION,
    DEFAULT_RENDER_OVERLAY_TEXT_COLOUR,
    DEFAULT_RENDER_OVERLAY_TITLE,
    DEFAULT_RENDER_OVERLAY_TITLE_FONT_SIZE,
    DEFAULT_RENDER_OVERLAY_TITLE_MARGIN_BOTTOM,
    DEFAULT_RENDER_OVERLAYS_LOCKED,
    RENDER_OVERLAY_ANIMATION_TYPE_HELP_ENTRIES,
    RENDER_OVERLAY_ANIMATION_TYPES,
    RENDER_OVERLAY_POSITIONS,
    RENDER_OVERLAY_SLIDE_DIRECTION_HELP_ENTRIES,
    RENDER_OVERLAY_SLIDE_DIRECTIONS,
    RENDER_OVERLAYS_FIELDS,
    RenderOverlayAnimationType,
    RenderOverlayPosition,
    RenderOverlaySlideDirection,
    default_render_overlay_animation_runtime_values,
    default_render_overlay_card_runtime_values,
    default_render_overlay_closing_animation_runtime_values,
    default_render_overlays_config,
    default_render_overlays_runtime_values,
    overlays_persist_values,
    parse_render_overlays_section,
)
from cleave.config_schema.render.layout import (
    DEFAULT_RENDER_LAYOUT_DENSITY,
    DEFAULT_RENDER_LAYOUT_MODE,
    DEFAULT_RENDER_LAYOUT_FEATHER_PCT,
    DEFAULT_RENDER_LAYOUT_INVERT,
    DEFAULT_RENDER_LAYOUT_LOCKED,
    DEFAULT_RENDER_LAYOUT_WASHOUT_GUARDS,
    DEFAULT_RENDER_LAYOUT_SEED,
    DEFAULT_RENDER_LAYOUT_TRANSITION,
    DEFAULT_RENDER_LAYOUT_TRANSITION_UNIT,
    DEFAULT_RENDER_LAYOUT_PATTERN,
    DEFAULT_RENDER_LAYOUT_PLASMA_DENSITY,
    DEFAULT_RENDER_LAYOUT_AUTO_VISIBILITY,
    DEFAULT_RENDER_LAYOUT_STEM_SENSITIVITY,
    DEFAULT_RENDER_LAYOUT_STEM_HOLD_BARS,
    DEFAULT_RENDER_LAYOUT_STEM_HOLD_SEC,
    DEFAULT_RENDER_LAYOUT_STEM_SNAP,
    STEM_HOLD_BARS_CHOICES,
    STEM_HOLD_SEC_CHOICES,
    STEM_SENSITIVITY_STEP,
    STEM_SENSITIVITY_STEP_LARGE,
    clamp_stem_hold_bars,
    clamp_stem_hold_sec,
    clamp_stem_sensitivity,
    LAYOUT_MODES,
    SPLIT_DENSITY_MAX,
    SPLIT_DENSITY_MIN,
    SPLIT_DENSITY_STEP,
    SPLIT_DENSITY_STEP_LARGE,
    SPLIT_FEATHER_PCT_MAX,
    SPLIT_FEATHER_PCT_MIN,
    SPLIT_FEATHER_PCT_STEP,
    SPLIT_FEATHER_PCT_STEP_LARGE,
    LAYOUT_TRANSITION_BARS,
    LAYOUT_TRANSITION_BEATS,
    LAYOUT_TRANSITION_MAX,
    LAYOUT_TRANSITION_MIN,
    LAYOUT_TRANSITION_STEP,
    LAYOUT_TRANSITION_STEP_LARGE,
    LAYOUT_TRANSITION_UNITS,
    SPLIT_PATTERNS,
    RENDER_LAYOUT_FIELDS,
    LayoutMode,
    LayoutTransitionUnit,
    SplitPattern,
    clamp_split_density,
    clamp_split_feather_pct,
    clamp_layout_transition,
    default_render_layout_runtime_values,
    default_split_density,
    parse_render_layout_section,
    layout_persist_values,
    layout_transition_steps,
)
from cleave.config_schema.render.post_fx import (
    BLOOM_BLEND_HELP_ENTRIES,
    BLOOM_BLENDS,
    BLOOM_RADIUS_PCT_MAX,
    BLOOM_RADIUS_PCT_MIN,
    BLOOM_STRENGTH_PCT_MAX,
    BLOOM_THRESHOLD_PCT_MAX,
    DEFAULT_BLOOM_BLEND,
    DEFAULT_BLOOM_ENABLED,
    DEFAULT_BLOOM_RADIUS_PCT,
    DEFAULT_BLOOM_STRENGTH_PCT,
    DEFAULT_BLOOM_THRESHOLD_PCT,
    BloomBlend,
    clamp_bloom_radius_pct,
    clamp_bloom_strength_pct,
    clamp_bloom_threshold_pct,
    default_bloom_runtime_values,
    DEFAULT_MIRROR_ENABLED,
    DEFAULT_MIRROR_FLIP,
    DEFAULT_MIRROR_MODE,
    DEFAULT_MIRROR_ROTATION_DEG,
    DEFAULT_MIRROR_SEGMENTS,
    DEFAULT_MIRROR_SPIN_DEG_PER_SEC,
    DEFAULT_MIRROR_ZOOM_PCT,
    MIRROR_MODE_HELP_ENTRIES,
    MIRROR_MODES,
    MIRROR_ROTATION_DEG_MAX,
    MIRROR_SEGMENTS_MAX,
    MIRROR_SEGMENTS_MIN,
    MIRROR_SPIN_DEG_PER_SEC_MAX,
    MIRROR_ZOOM_PCT_MAX,
    MIRROR_ZOOM_PCT_MIN,
    MirrorMode,
    clamp_mirror_rotation_deg,
    clamp_mirror_segments,
    clamp_mirror_spin_deg_per_sec,
    clamp_mirror_zoom_pct,
    default_mirror_runtime_values,
    COLOUR_HUE_DEG_MAX,
    COLOUR_SATURATION_PCT_MAX,
    COLOUR_SIGNED_PCT_MAX,
    DEFAULT_COLOUR_BRIGHTNESS_PCT,
    DEFAULT_COLOUR_CONTRAST_PCT,
    DEFAULT_COLOUR_ENABLED,
    DEFAULT_COLOUR_HIGHLIGHTS_PCT,
    DEFAULT_COLOUR_HUE_DEG,
    DEFAULT_COLOUR_MIDTONES_PCT,
    DEFAULT_COLOUR_SATURATION_PCT,
    DEFAULT_COLOUR_SHADOWS_PCT,
    DEFAULT_COLOUR_TEMPERATURE_PCT,
    clamp_colour_hue_deg,
    clamp_colour_saturation_pct,
    clamp_colour_signed_pct,
    default_colour_runtime_values,
    DEFAULT_FADE_CURVE,
    DEFAULT_FADE_ENABLED,
    DEFAULT_FADE_IN_END,
    DEFAULT_FADE_IN_START,
    DEFAULT_FADE_OUT_END,
    DEFAULT_FADE_OUT_START,
    DEFAULT_RENDER_POST_FX_LOCKED,
    FADE_CURVE_HELP_ENTRIES,
    FADE_CURVES,
    RENDER_POST_FX_FIELDS,
    FadeCurve,
    clamp_fade_in_end,
    clamp_fade_out_start,
    clamp_fade_seconds,
    default_fade_runtime_values,
    default_fade_side_runtime_values,
    default_render_post_fx_runtime_values,
    parse_render_post_fx_section,
    post_fx_persist_values,
)
from cleave.config_schema.render.stack import (
    CHROMA_BOOST_AMOUNT_PCT_MAX,
    CHROMA_BOOST_AMOUNT_PCT_MIN,
    CHROMA_BOOST_APPLY_MODE_HELP_ENTRIES,
    CHROMA_BOOST_APPLY_MODES,
    CHROMA_BOOST_VARIANT_HELP_ENTRIES,
    CHROMA_BOOST_VARIANTS,
    DEFAULT_CHROMA_BOOST_AMOUNT_PCT,
    DEFAULT_CHROMA_BOOST_APPLY_MODE,
    DEFAULT_CHROMA_BOOST_ENABLED,
    DEFAULT_CHROMA_BOOST_VARIANT,
    ChromaBoostApplyMode,
    ChromaBoostVariant,
    clamp_chroma_boost_amount_pct,
    default_chroma_boost_runtime_values,
    DEFAULT_HIGHLIGHT_ROLLOFF_APPLY_MODE,
    DEFAULT_HIGHLIGHT_ROLLOFF_CEILING_PCT,
    DEFAULT_HIGHLIGHT_ROLLOFF_CURVE,
    DEFAULT_HIGHLIGHT_ROLLOFF_ENABLED,
    DEFAULT_HIGHLIGHT_ROLLOFF_SOFTNESS_PCT,
    DEFAULT_HIGHLIGHT_ROLLOFF_STRENGTH_PCT,
    DEFAULT_HIGHLIGHT_ROLLOFF_THRESHOLD_PCT,
    DEFAULT_VISUAL_LIMITER_ENABLED,
    DEFAULT_VISUAL_LIMITER_RATIO,
    DEFAULT_VISUAL_LIMITER_RELEASE,
    DEFAULT_VISUAL_LIMITER_THRESHOLD,
    HIGHLIGHT_ROLLOFF_APPLY_MODES,
    HIGHLIGHT_ROLLOFF_APPLY_MODE_HELP_ENTRIES,
    HIGHLIGHT_ROLLOFF_CURVES,
    HIGHLIGHT_ROLLOFF_CURVE_HELP_ENTRIES,
    HIGHLIGHT_ROLLOFF_STRENGTH_PCT_MAX,
    HIGHLIGHT_ROLLOFF_THRESHOLD_PCT_MAX,
    HIGHLIGHT_ROLLOFF_THRESHOLD_PCT_MIN,
    HighlightRolloffApplyMode,
    HighlightRolloffCurve,
    VISUAL_LIMITER_RATIO_STEP,
    VISUAL_LIMITER_RELEASE_STEP,
    VISUAL_LIMITER_THRESHOLD_STEP,
    clamp_highlight_rolloff_ceiling_pct,
    clamp_highlight_rolloff_softness_pct,
    clamp_highlight_rolloff_strength_pct,
    clamp_highlight_rolloff_threshold_pct,
    clamp_visual_limiter_ratio,
    clamp_visual_limiter_release,
    clamp_visual_limiter_threshold,
    default_highlight_rolloff_runtime_values,
    default_visual_limiter_runtime_values,
)

def parse_render_section(data: dict[str, Any]) -> Any | None:
    from cleave.config import RenderConfig

    render = data.get("render")
    if render is None:
        return None
    render_map = as_mapping(render, "render")
    overlays_raw = render_map.get("overlays")
    post_fx_raw = render_map.get("post_fx")
    layout_raw = render_map.get("layout")
    overlays = (
        parse_render_overlays_section(as_mapping(overlays_raw, "render.overlays"))
        if overlays_raw is not None
        else None
    )
    post_fx = (
        parse_render_post_fx_section(as_mapping(post_fx_raw, "render.post_fx"))
        if post_fx_raw is not None
        else None
    )
    layout = (
        parse_render_layout_section(
            as_mapping(layout_raw, "render.layout")
        )
        if layout_raw is not None
        else None
    )
    return RenderConfig(
        overlays=overlays,
        post_fx=post_fx,
        layout=layout,
    )


def persist_render(ctx: PersistCtx) -> dict[str, Any]:
    overlays = dump_section_fields(
        RENDER_OVERLAYS_FIELDS,
        overlays_persist_values(ctx),
        ctx,
    )
    post_fx = dump_section_fields(
        RENDER_POST_FX_FIELDS, post_fx_persist_values(ctx), ctx
    )
    layout = dump_section_fields(
        RENDER_LAYOUT_FIELDS, layout_persist_values(ctx), ctx
    )
    return {
        "overlays": overlays,
        "post_fx": post_fx,
        "layout": layout,
    }
