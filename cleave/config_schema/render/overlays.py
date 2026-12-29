"""Text layer YAML parse, serialize, and defaults."""

from __future__ import annotations

import math
from dataclasses import asdict, replace
from typing import Any, Literal

from cleave.config_schema.descriptors import (
    FieldDescriptor,
    ParseCtx,
    PersistCtx,
    SchemaField,
    SectionDescriptor,
    as_mapping,
    dump_hex_colour,
    dump_scalar,
    dump_section_fields,
    parse_hex_colour,
    parse_non_negative_float,
    parse_non_negative_int,
    parse_scalar,
    parse_section_fields,
)
from cleave.placement import (
    CARD_ANCHORS,
    PLACEMENT_SAFE_MARGIN,
    CardAnchor,
    CardPlacement,
    card_at_spot,
    clamp_card_scale,
    clamp_card_wrap_width,
)
from cleave.text_layers import TextClip, TextClips, ordered_clips

RenderOverlayAnimationType = Literal[
    "fade", "slide", "slide-fade", "cascade", "wipe", "cascade-wipe"
]

RENDER_OVERLAY_ANIMATION_TYPES: tuple[RenderOverlayAnimationType, ...] = (
    "fade",
    "slide",
    "slide-fade",
    "cascade",
    "wipe",
    "cascade-wipe",
)

RENDER_OVERLAY_ANIMATION_TYPE_HELP_ENTRIES: tuple[
    tuple[RenderOverlayAnimationType, str], ...
] = (
    ("fade", "fades in and out."),
    ("slide", "slides in from an edge."),
    ("slide-fade", "slides and fades."),
    ("cascade", "each part of the card slides in after the one before."),
    ("wipe", "a wipe shows the card in place."),
    ("cascade-wipe", "each part of the card wipes in after the one before."),
)

DEFAULT_RENDER_OVERLAY_ANIMATION_TYPE: RenderOverlayAnimationType = "fade"

RenderOverlaySlideDirection = Literal["left", "right", "top", "bottom"]

RENDER_OVERLAY_SLIDE_DIRECTIONS: tuple[RenderOverlaySlideDirection, ...] = (
    "left",
    "right",
    "top",
    "bottom",
)

RENDER_OVERLAY_SLIDE_DIRECTION_HELP_ENTRIES: tuple[
    tuple[RenderOverlaySlideDirection, str], ...
] = (
    ("left", "enter from the left."),
    ("right", "enter from the right."),
    ("top", "enter from the top."),
    ("bottom", "enter from the bottom."),
)

DEFAULT_RENDER_OVERLAY_SLIDE_DIRECTION: RenderOverlaySlideDirection = "left"

# Seconds each entrance and exit takes (per part of the card for cascades).
DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION = 0.8
RENDER_OVERLAY_ANIMATION_DURATION_MIN = 0.05

RenderOverlayAnimationEasing = Literal["linear", "smooth", "cubic", "expo", "back"]

RENDER_OVERLAY_ANIMATION_EASINGS: tuple[RenderOverlayAnimationEasing, ...] = (
    "linear",
    "smooth",
    "cubic",
    "expo",
    "back",
)

RENDER_OVERLAY_ANIMATION_EASING_HELP_ENTRIES: tuple[
    tuple[RenderOverlayAnimationEasing, str], ...
] = (
    ("linear", "moves at one steady speed."),
    ("smooth", "speeds up, then slows down."),
    ("cubic", "starts fast and slows gently."),
    ("expo", "starts fast and settles sharply."),
    ("back", "overshoots a little, then settles."),
)

DEFAULT_RENDER_OVERLAY_ANIMATION_EASING: RenderOverlayAnimationEasing = "expo"

DEFAULT_RENDER_OVERLAY_PLACEMENT = CardPlacement(
    "bottom-left", PLACEMENT_SAFE_MARGIN, 1.0 - PLACEMENT_SAFE_MARGIN
)
DEFAULT_RENDER_OVERLAY_FONT = "monospace"
DEFAULT_RENDER_OVERLAY_TITLE_FONT_SIZE = 24
DEFAULT_RENDER_OVERLAY_TITLE_MARGIN_BOTTOM = 10
DEFAULT_RENDER_OVERLAY_BODY_FONT_SIZE = 18
DEFAULT_RENDER_OVERLAY_TEXT_COLOUR = (255, 255, 255)
DEFAULT_RENDER_OVERLAY_BACKGROUND_PADDING = 20
DEFAULT_RENDER_OVERLAY_BACKGROUND_COLOUR = (0, 0, 0)
DEFAULT_RENDER_OVERLAY_BACKGROUND_OPACITY = 0.7
DEFAULT_RENDER_OVERLAY_BORDER_COLOUR = (255, 255, 255)
DEFAULT_RENDER_OVERLAY_BORDER_WIDTH = 4
# A card shows its clips' titles. Plain text keeps them, for changing back.
TextLayerType = Literal["text", "card"]
TEXT_LAYER_TYPES: tuple[TextLayerType, ...] = ("text", "card")
TextAlign = Literal["left", "centre", "right"]
TEXT_ALIGNS: tuple[TextAlign, ...] = ("left", "centre", "right")
DEFAULT_RENDER_TEXT_LAYER_ALIGN: TextAlign = "centre"
DEFAULT_RENDER_TEXT_LAYER_NAME = "Text"
DEFAULT_RENDER_TEXT_LAYER_ENABLED = True
# A new card is numbered under this name.
DEFAULT_RENDER_CARD_NAME = "Card"
DEFAULT_RENDER_TEXT_LAYER_LOCKED = False
DEFAULT_RENDER_OVERLAYS_LOCKED = False
# What Add text layer makes: words in the middle of the frame, to drag from there.
NEW_TEXT_CLIP_TEXT = "Text"
NEW_TEXT_CLIP_TITLE = "Title"
NEW_TEXT_CLIP_SEC = 5.0
NEW_TEXT_LAYER_SPOT: CardAnchor = "centre"
# A new layer of type card, as a project file has it: the look of the card a new
# project starts with (assets/project-templates).
NEW_CARD_LAYER: dict[str, Any] = {
    "title": {
        "font_size": 40,
        "colour": "#f0f4ff",
        "background_colour": "#5b6fd6",
        "margin_bottom": 12,
    },
    "text": {"font_size": 26, "colour": "#b8c4e0", "align": "left"},
    "animation": {"type": "cascade", "slide_direction": "left"},
    "background": {
        "padding": 24,
        "colour": "#0c1020",
        "opacity": 0.85,
        "border": {"colour": "#5b6fd6", "width": 2},
    },
}


def _parse_card_anchor(value: Any, ctx: ParseCtx, label: str) -> CardAnchor:
    if value not in CARD_ANCHORS:
        allowed = ", ".join(f"'{anchor}'" for anchor in CARD_ANCHORS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


def _parse_card_share(value: Any, ctx: ParseCtx, label: str) -> float:
    """A share of the frame. Below 0 or over 1 when the card hangs off an edge."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a number")
    if not math.isfinite(value):
        raise ValueError(f"{label} must be finite")
    return float(value)


def _parse_card_scale(value: Any, ctx: ParseCtx, label: str) -> float:
    return clamp_card_scale(parse_non_negative_float(value, ctx, label))


def _parse_card_wrap_width(value: Any, ctx: ParseCtx, label: str) -> float | None:
    if value is None:
        return None
    return clamp_card_wrap_width(parse_non_negative_float(value, ctx, label))


def _parse_render_overlay_animation_type(
    value: Any,
    ctx: ParseCtx,
    label: str,
) -> RenderOverlayAnimationType:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in RENDER_OVERLAY_ANIMATION_TYPES:
        allowed = ", ".join(f"'{item}'" for item in RENDER_OVERLAY_ANIMATION_TYPES)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


def _parse_render_overlay_slide_direction(
    value: Any,
    ctx: ParseCtx,
    label: str,
) -> RenderOverlaySlideDirection:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in RENDER_OVERLAY_SLIDE_DIRECTIONS:
        allowed = ", ".join(f"'{item}'" for item in RENDER_OVERLAY_SLIDE_DIRECTIONS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


def _parse_render_overlay_animation_easing(
    value: Any,
    ctx: ParseCtx,
    label: str,
) -> RenderOverlayAnimationEasing:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in RENDER_OVERLAY_ANIMATION_EASINGS:
        allowed = ", ".join(f"'{item}'" for item in RENDER_OVERLAY_ANIMATION_EASINGS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


def _parse_render_overlay_animation_duration(
    raw: Any, ctx: ParseCtx, label: str
) -> float:
    return max(
        RENDER_OVERLAY_ANIMATION_DURATION_MIN,
        parse_non_negative_float(raw, ctx, label),
    )


def _parse_overlay_content(raw: Any, ctx: ParseCtx, label: str) -> str:
    content = str(raw if raw is not None else "")
    if content.endswith("\n"):
        content = content[:-1]
    return content


def _dump_overlay_content(value: str, ctx: PersistCtx) -> str:
    if "\n" in value:
        return value + "\n"
    return value


def _parse_overlay_font(raw: Any, ctx: ParseCtx, label: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return raw.strip()


def _parse_optional_background_colour(
    raw: Any, ctx: ParseCtx, label: str
) -> tuple[int, int, int] | None:
    if raw is None:
        return None
    if isinstance(raw, str) and raw.strip() == "":
        return None
    return parse_hex_colour(raw, label)


def _build_render_overlay_border(parsed: dict[str, Any]) -> Any:
    from cleave.config import RenderOverlayBorderConfig

    return RenderOverlayBorderConfig(
        colour=parsed["colour"],
        width=parsed["width"],
    )


def _build_render_overlay_background(parsed: dict[str, Any]) -> Any:
    from cleave.config import RenderOverlayBackgroundConfig

    return RenderOverlayBackgroundConfig(
        padding=parsed["padding"],
        colour=parsed["colour"],
        opacity=parsed["opacity"],
        border=parsed["border"],
    )


def _overlay_text_style_fields(font_size_default: int) -> tuple[FieldDescriptor, ...]:
    return (
        FieldDescriptor(
            "font",
            DEFAULT_RENDER_OVERLAY_FONT,
            _parse_overlay_font,
            dump_scalar,
        ),
        FieldDescriptor(
            "font_size",
            font_size_default,
            parse_non_negative_int,
            dump_scalar,
        ),
        FieldDescriptor(
            "colour",
            DEFAULT_RENDER_OVERLAY_TEXT_COLOUR,
            lambda raw, ctx, label: parse_hex_colour(raw, label),
            dump_hex_colour,
        ),
        FieldDescriptor(
            "background_colour",
            None,
            _parse_optional_background_colour,
            dump_hex_colour,
            omit_when=lambda value: value is None,
        ),
    )


RENDER_OVERLAY_BORDER_SECTION = SectionDescriptor(
    yaml_key="border",
    fields=(
        FieldDescriptor(
            "colour",
            DEFAULT_RENDER_OVERLAY_BORDER_COLOUR,
            lambda raw, ctx, label: parse_hex_colour(
                "#ffffff" if raw is None else raw, label
            ),
            dump_hex_colour,
        ),
        FieldDescriptor(
            "width",
            DEFAULT_RENDER_OVERLAY_BORDER_WIDTH,
            parse_non_negative_int,
            dump_scalar,
        ),
    ),
    build=_build_render_overlay_border,
)

RENDER_OVERLAY_BACKGROUND_SECTION = SectionDescriptor(
    yaml_key="background",
    fields=(
        FieldDescriptor(
            "padding",
            DEFAULT_RENDER_OVERLAY_BACKGROUND_PADDING,
            parse_non_negative_int,
            dump_scalar,
        ),
        FieldDescriptor(
            "colour",
            DEFAULT_RENDER_OVERLAY_BACKGROUND_COLOUR,
            lambda raw, ctx, label: parse_hex_colour(
                "#000000" if raw is None else raw, label
            ),
            dump_hex_colour,
        ),
        FieldDescriptor(
            "opacity",
            DEFAULT_RENDER_OVERLAY_BACKGROUND_OPACITY,
            parse_non_negative_float,
            dump_scalar,
        ),
        RENDER_OVERLAY_BORDER_SECTION,
    ),
    build=_build_render_overlay_background,
)


RENDER_OVERLAY_PLACEMENT_SECTION = SectionDescriptor(
    yaml_key="placement",
    fields=(
        FieldDescriptor(
            "anchor",
            DEFAULT_RENDER_OVERLAY_PLACEMENT.anchor,
            _parse_card_anchor,
            dump_scalar,
        ),
        FieldDescriptor(
            "x", DEFAULT_RENDER_OVERLAY_PLACEMENT.x, _parse_card_share, dump_scalar
        ),
        FieldDescriptor(
            "y", DEFAULT_RENDER_OVERLAY_PLACEMENT.y, _parse_card_share, dump_scalar
        ),
        FieldDescriptor(
            "scale",
            DEFAULT_RENDER_OVERLAY_PLACEMENT.scale,
            _parse_card_scale,
            dump_scalar,
        ),
        FieldDescriptor(
            "wrap",
            DEFAULT_RENDER_OVERLAY_PLACEMENT.wrap,
            lambda raw, _ctx, _label: bool(raw),
            dump_scalar,
        ),
        # Kept while wrap is off. Null until it is first set.
        FieldDescriptor(
            "wrap_width",
            DEFAULT_RENDER_OVERLAY_PLACEMENT.wrap_width,
            _parse_card_wrap_width,
            dump_scalar,
        ),
    ),
    build=lambda parsed: CardPlacement(**parsed),
)


def _render_overlay_animation_shared_fields() -> tuple[FieldDescriptor, ...]:
    return (
        FieldDescriptor(
            "type",
            DEFAULT_RENDER_OVERLAY_ANIMATION_TYPE,
            _parse_render_overlay_animation_type,
            dump_scalar,
        ),
        FieldDescriptor(
            "slide_direction",
            DEFAULT_RENDER_OVERLAY_SLIDE_DIRECTION,
            _parse_render_overlay_slide_direction,
            dump_scalar,
        ),
        FieldDescriptor(
            "duration",
            DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION,
            _parse_render_overlay_animation_duration,
            dump_scalar,
        ),
        FieldDescriptor(
            "easing",
            DEFAULT_RENDER_OVERLAY_ANIMATION_EASING,
            _parse_render_overlay_animation_easing,
            dump_scalar,
        ),
    )


def _build_render_text_layer_title(parsed: dict[str, Any]) -> Any:
    from cleave.config import RenderTextLayerTitleConfig

    return RenderTextLayerTitleConfig(**parsed)


def _build_render_text_layer_style(parsed: dict[str, Any]) -> Any:
    from cleave.config import RenderTextLayerStyleConfig

    return RenderTextLayerStyleConfig(**parsed)


def _build_render_text_layer_animation(parsed: dict[str, Any]) -> Any:
    from cleave.config import RenderTextLayerAnimationConfig

    return RenderTextLayerAnimationConfig(**parsed)


def _parse_text_align(raw: Any, ctx: ParseCtx, label: str) -> TextAlign:
    if raw not in TEXT_ALIGNS:
        allowed = ", ".join(f"'{item}'" for item in TEXT_ALIGNS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return raw


def _parse_text_layer_string(raw: Any, ctx: ParseCtx, label: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return raw


def _parse_text_clip_time(
    clip_map: dict[str, Any], key: str, label: str
) -> float:
    raw = clip_map.get(key)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError(f"{label}.{key} must be a number")
    if not math.isfinite(raw) or raw < 0:
        raise ValueError(f"{label}.{key} must be a time from 0 up")
    return float(raw)


def _parse_text_clips(raw: Any, ctx: ParseCtx, label: str) -> TextClips:
    if not isinstance(raw, list):
        raise ValueError(f"{label} must be a list")
    clips: list[TextClip] = []
    for index, item in enumerate(raw):
        clip_label = f"{label}[{index}]"
        clip_map = as_mapping(item, clip_label)
        start = _parse_text_clip_time(clip_map, "start", clip_label)
        end = _parse_text_clip_time(clip_map, "end", clip_label)
        if end <= start:
            raise ValueError(f"{clip_label}.end must be after its start")
        text = _parse_overlay_content(clip_map.get("text"), ctx, f"{clip_label}.text")
        title = _parse_overlay_content(
            clip_map.get("title"), ctx, f"{clip_label}.title"
        )
        clips.append(TextClip(start, end, text, title))
    try:
        return ordered_clips(clips)
    except ValueError as exc:
        raise ValueError(f"{label}: {exc}") from exc


def _dump_text_clip(clip: dict[str, Any], ctx: PersistCtx) -> dict[str, Any]:
    dumped = {"start": clip["start"], "end": clip["end"]}
    if clip["title"]:
        dumped["title"] = _dump_overlay_content(clip["title"], ctx)
    return {**dumped, "text": _dump_overlay_content(clip["text"], ctx)}


def _dump_text_clips(clips: list[dict[str, Any]], ctx: PersistCtx) -> Any:
    return [_dump_text_clip(clip, ctx) for clip in clips]


RENDER_TEXT_LAYER_FIELDS: tuple[SchemaField, ...] = (
    # No defaults: ``parse_layers_section`` refuses a layer without them.
    FieldDescriptor("id", None, parse_scalar, dump_scalar),
    FieldDescriptor("type", None, parse_scalar, dump_scalar),
    FieldDescriptor(
        "name",
        DEFAULT_RENDER_TEXT_LAYER_NAME,
        _parse_text_layer_string,
        dump_scalar,
    ),
    FieldDescriptor(
        "enabled",
        DEFAULT_RENDER_TEXT_LAYER_ENABLED,
        lambda raw, _ctx, _label: bool(raw),
        dump_scalar,
    ),
    FieldDescriptor(
        "locked",
        DEFAULT_RENDER_TEXT_LAYER_LOCKED,
        lambda raw, _ctx, _label: bool(raw),
        dump_scalar,
    ),
    SectionDescriptor(
        yaml_key="title",
        fields=(
            *_overlay_text_style_fields(DEFAULT_RENDER_OVERLAY_TITLE_FONT_SIZE),
            FieldDescriptor(
                "margin_bottom",
                DEFAULT_RENDER_OVERLAY_TITLE_MARGIN_BOTTOM,
                parse_non_negative_int,
                dump_scalar,
            ),
        ),
        build=_build_render_text_layer_title,
    ),
    SectionDescriptor(
        yaml_key="text",
        fields=(
            *_overlay_text_style_fields(DEFAULT_RENDER_OVERLAY_BODY_FONT_SIZE),
            FieldDescriptor(
                "align",
                DEFAULT_RENDER_TEXT_LAYER_ALIGN,
                _parse_text_align,
                dump_scalar,
            ),
        ),
        build=_build_render_text_layer_style,
    ),
    SectionDescriptor(
        yaml_key="animation",
        fields=_render_overlay_animation_shared_fields(),
        build=_build_render_text_layer_animation,
    ),
    RENDER_OVERLAY_PLACEMENT_SECTION,
    RENDER_OVERLAY_BACKGROUND_SECTION,
    FieldDescriptor("clips", (), _parse_text_clips, _dump_text_clips),
)


def parse_text_layer(layer_raw: dict[str, Any], ctx: ParseCtx, label: str) -> Any:
    """One text layer. Its id and type are already checked."""
    from cleave.config import RenderTextLayerConfig

    return RenderTextLayerConfig(
        **parse_section_fields(layer_raw, RENDER_TEXT_LAYER_FIELDS, ctx, label)
    )


def new_text_layer(layer_id: str, name: str, clips: TextClips) -> Any:
    """A text layer with the default look, placed in the middle of the frame."""
    layer = parse_text_layer(
        {"id": layer_id, "type": "text", "name": name}, ParseCtx(), layer_id
    )
    return replace(
        layer,
        placement=card_at_spot(layer.placement, NEW_TEXT_LAYER_SPOT),
        clips=clips,
    )


def new_card_layer(layer_id: str, name: str, clips: TextClips) -> Any:
    """A card in the look and corner of the one a new project starts with."""
    layer = parse_text_layer(
        {"id": layer_id, "type": "card", "name": name, **NEW_CARD_LAYER},
        ParseCtx(),
        layer_id,
    )
    return replace(layer, clips=clips)


def persist_text_layers(ctx: PersistCtx) -> list[dict[str, Any]]:
    """The text layers, front to back. One lock holds them all, so each has it."""
    overlays = ctx.session.overlays
    return [
        dump_section_fields(
            RENDER_TEXT_LAYER_FIELDS,
            {**asdict(layer), "locked": overlays.locked},
            ctx,
        )
        for layer in overlays.text_layers
    ]
