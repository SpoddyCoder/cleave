"""Text layer YAML parse, serialize, and defaults."""

from __future__ import annotations

import math
from dataclasses import asdict, replace
from functools import lru_cache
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
    dump_section,
    dump_section_fields,
    parse_hex_colour,
    parse_non_negative_float,
    parse_non_negative_int,
    parse_scalar,
    parse_section,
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
from cleave.text_layers import TextClip, TextClips, TextLook, ordered_clips

TextAnimationType = Literal[
    "none", "fade", "slide", "slide-fade", "cascade", "wipe", "cascade-wipe"
]

TEXT_ANIMATION_TYPES: tuple[TextAnimationType, ...] = (
    "none",
    "fade",
    "slide",
    "slide-fade",
    "cascade",
    "wipe",
    "cascade-wipe",
)

TEXT_ANIMATION_TYPE_HELP_ENTRIES: tuple[
    tuple[TextAnimationType, str], ...
] = (
    ("none", "appears and disappears at once."),
    ("fade", "fades in and out."),
    ("slide", "slides in from an edge."),
    ("slide-fade", "slides and fades."),
    ("cascade", "each part of the text slides in after the one before."),
    ("wipe", "a wipe shows the text in place."),
    ("cascade-wipe", "each part of the text wipes in after the one before."),
)

DEFAULT_TEXT_ANIMATION_TYPE: TextAnimationType = "fade"

TextSlideDirection = Literal["left", "right", "top", "bottom"]

TEXT_SLIDE_DIRECTIONS: tuple[TextSlideDirection, ...] = (
    "left",
    "right",
    "top",
    "bottom",
)

TEXT_SLIDE_DIRECTION_HELP_ENTRIES: tuple[
    tuple[TextSlideDirection, str], ...
] = (
    ("left", "enter from the left."),
    ("right", "enter from the right."),
    ("top", "enter from the top."),
    ("bottom", "enter from the bottom."),
)

DEFAULT_TEXT_SLIDE_DIRECTION: TextSlideDirection = "left"

# Seconds each entrance and exit takes (per part of the text for cascades).
DEFAULT_TEXT_ANIMATION_DURATION = 0.8
TEXT_ANIMATION_DURATION_MIN = 0.05

TextAnimationEasing = Literal["linear", "smooth", "cubic", "expo", "back"]

TEXT_ANIMATION_EASINGS: tuple[TextAnimationEasing, ...] = (
    "linear",
    "smooth",
    "cubic",
    "expo",
    "back",
)

TEXT_ANIMATION_EASING_HELP_ENTRIES: tuple[
    tuple[TextAnimationEasing, str], ...
] = (
    ("linear", "moves at one steady speed."),
    ("smooth", "speeds up, then slows down."),
    ("cubic", "starts fast and slows gently."),
    ("expo", "starts fast and settles sharply."),
    ("back", "overshoots a little, then settles."),
)

DEFAULT_TEXT_ANIMATION_EASING: TextAnimationEasing = "expo"

DEFAULT_TEXT_PLACEMENT = CardPlacement(
    "bottom-left", PLACEMENT_SAFE_MARGIN, 1.0 - PLACEMENT_SAFE_MARGIN
)
DEFAULT_TEXT_FONT = "monospace"
DEFAULT_TEXT_TITLE_FONT_SIZE = 24
DEFAULT_TEXT_TITLE_MARGIN_BOTTOM = 10
DEFAULT_TEXT_BODY_FONT_SIZE = 18
DEFAULT_TEXT_COLOUR = (255, 255, 255)
DEFAULT_TEXT_BACKGROUND_PADDING = 20
DEFAULT_TEXT_BACKGROUND_COLOUR = (0, 0, 0)
DEFAULT_TEXT_BACKGROUND_OPACITY = 0.7
DEFAULT_TEXT_BORDER_COLOUR = (255, 255, 255)
DEFAULT_TEXT_BORDER_WIDTH = 4
# Tells a text layer from a visualizer in the project file.
TEXT_TYPE = "text"
TextAlign = Literal["left", "centre", "right"]
TEXT_ALIGNS: tuple[TextAlign, ...] = ("left", "centre", "right")
DEFAULT_TEXT_LAYER_ALIGN: TextAlign = "centre"
# A layer needs no name. An unnamed one goes by how many clips it has.
DEFAULT_TEXT_LAYER_NAME = ""
# The most characters of a name that fit the timeline strip's row header after "TXT: ".
TEXT_LAYER_NAME_MAX = 9
DEFAULT_TEXT_LAYER_ENABLED = True
DEFAULT_TEXT_LAYER_LOCKED = False
# What Add layer > Text makes: words in the middle of the frame, to drag from there.
NEW_TEXT_CLIP_BODY = "Text"
NEW_TEXT_CLIP_SEC = 5.0
NEW_TEXT_SPOT: CardAnchor = "centre"
# The look of a new text layer's first clip, as a project file has it. The credits
# a new project starts with have it too (``default_credits``).
NEW_TEXT_LOOK: dict[str, Any] = {
    "title": {
        "font_size": 40,
        "colour": "#f0f4ff",
        "background_colour": "#5b6fd6",
        "margin_bottom": 12,
    },
    "body": {"font_size": 26, "colour": "#b8c4e0", "align": "left"},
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
    """A share of the frame. Below 0 or over 1 when the text hangs off an edge."""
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


def _parse_text_animation_type(
    value: Any,
    ctx: ParseCtx,
    label: str,
) -> TextAnimationType:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in TEXT_ANIMATION_TYPES:
        allowed = ", ".join(f"'{item}'" for item in TEXT_ANIMATION_TYPES)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


def _parse_text_slide_direction(
    value: Any,
    ctx: ParseCtx,
    label: str,
) -> TextSlideDirection:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in TEXT_SLIDE_DIRECTIONS:
        allowed = ", ".join(f"'{item}'" for item in TEXT_SLIDE_DIRECTIONS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


def _parse_text_animation_easing(
    value: Any,
    ctx: ParseCtx,
    label: str,
) -> TextAnimationEasing:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be a string")
    if value not in TEXT_ANIMATION_EASINGS:
        allowed = ", ".join(f"'{item}'" for item in TEXT_ANIMATION_EASINGS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return value


def _parse_text_animation_duration(
    raw: Any, ctx: ParseCtx, label: str
) -> float:
    return max(
        TEXT_ANIMATION_DURATION_MIN,
        parse_non_negative_float(raw, ctx, label),
    )


def _parse_text_content(raw: Any, ctx: ParseCtx, label: str) -> str:
    content = str(raw if raw is not None else "")
    if content.endswith("\n"):
        content = content[:-1]
    return content


def _dump_text_content(value: str, ctx: PersistCtx) -> str:
    if "\n" in value:
        return value + "\n"
    return value


def _parse_text_font(raw: Any, ctx: ParseCtx, label: str) -> str:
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


def _build_text_border(parsed: dict[str, Any]) -> Any:
    from cleave.config import TextBorderConfig

    return TextBorderConfig(
        colour=parsed["colour"],
        width=parsed["width"],
    )


def _build_text_background(parsed: dict[str, Any]) -> Any:
    from cleave.config import TextBackgroundConfig

    return TextBackgroundConfig(
        padding=parsed["padding"],
        colour=parsed["colour"],
        opacity=parsed["opacity"],
        border=parsed["border"],
    )


def _text_style_fields(font_size_default: int) -> tuple[FieldDescriptor, ...]:
    return (
        FieldDescriptor(
            "font",
            DEFAULT_TEXT_FONT,
            _parse_text_font,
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
            DEFAULT_TEXT_COLOUR,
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


TEXT_BORDER_SECTION = SectionDescriptor(
    yaml_key="border",
    fields=(
        FieldDescriptor(
            "colour",
            DEFAULT_TEXT_BORDER_COLOUR,
            lambda raw, ctx, label: parse_hex_colour(
                "#ffffff" if raw is None else raw, label
            ),
            dump_hex_colour,
        ),
        FieldDescriptor(
            "width",
            DEFAULT_TEXT_BORDER_WIDTH,
            parse_non_negative_int,
            dump_scalar,
        ),
    ),
    build=_build_text_border,
)

TEXT_BACKGROUND_SECTION = SectionDescriptor(
    yaml_key="background",
    fields=(
        FieldDescriptor(
            "padding",
            DEFAULT_TEXT_BACKGROUND_PADDING,
            parse_non_negative_int,
            dump_scalar,
        ),
        FieldDescriptor(
            "colour",
            DEFAULT_TEXT_BACKGROUND_COLOUR,
            lambda raw, ctx, label: parse_hex_colour(
                "#000000" if raw is None else raw, label
            ),
            dump_hex_colour,
        ),
        FieldDescriptor(
            "opacity",
            DEFAULT_TEXT_BACKGROUND_OPACITY,
            parse_non_negative_float,
            dump_scalar,
        ),
        TEXT_BORDER_SECTION,
    ),
    build=_build_text_background,
)


TEXT_PLACEMENT_SECTION = SectionDescriptor(
    yaml_key="placement",
    fields=(
        FieldDescriptor(
            "anchor",
            DEFAULT_TEXT_PLACEMENT.anchor,
            _parse_card_anchor,
            dump_scalar,
        ),
        FieldDescriptor(
            "x", DEFAULT_TEXT_PLACEMENT.x, _parse_card_share, dump_scalar
        ),
        FieldDescriptor(
            "y", DEFAULT_TEXT_PLACEMENT.y, _parse_card_share, dump_scalar
        ),
        FieldDescriptor(
            "scale",
            DEFAULT_TEXT_PLACEMENT.scale,
            _parse_card_scale,
            dump_scalar,
        ),
        FieldDescriptor(
            "wrap",
            DEFAULT_TEXT_PLACEMENT.wrap,
            lambda raw, _ctx, _label: bool(raw),
            dump_scalar,
        ),
        # Kept while wrap is off. Null until it is first set.
        FieldDescriptor(
            "wrap_width",
            DEFAULT_TEXT_PLACEMENT.wrap_width,
            _parse_card_wrap_width,
            dump_scalar,
        ),
    ),
    build=lambda parsed: CardPlacement(**parsed),
)


def _text_animation_fields() -> tuple[FieldDescriptor, ...]:
    return (
        FieldDescriptor(
            "type",
            DEFAULT_TEXT_ANIMATION_TYPE,
            _parse_text_animation_type,
            dump_scalar,
        ),
        FieldDescriptor(
            "slide_direction",
            DEFAULT_TEXT_SLIDE_DIRECTION,
            _parse_text_slide_direction,
            dump_scalar,
        ),
        FieldDescriptor(
            "duration",
            DEFAULT_TEXT_ANIMATION_DURATION,
            _parse_text_animation_duration,
            dump_scalar,
        ),
        FieldDescriptor(
            "easing",
            DEFAULT_TEXT_ANIMATION_EASING,
            _parse_text_animation_easing,
            dump_scalar,
        ),
    )


def _build_text_layer_title(parsed: dict[str, Any]) -> Any:
    from cleave.config import TextLayerTitleConfig

    return TextLayerTitleConfig(**parsed)


def _build_text_layer_body(parsed: dict[str, Any]) -> Any:
    from cleave.config import TextLayerBodyConfig

    return TextLayerBodyConfig(**parsed)


def _build_text_layer_animation(parsed: dict[str, Any]) -> Any:
    from cleave.config import TextLayerAnimationConfig

    return TextLayerAnimationConfig(**parsed)


def _parse_text_align(raw: Any, ctx: ParseCtx, label: str) -> TextAlign:
    if raw not in TEXT_ALIGNS:
        allowed = ", ".join(f"'{item}'" for item in TEXT_ALIGNS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return raw


def _parse_text_layer_string(raw: Any, ctx: ParseCtx, label: str) -> str:
    if not isinstance(raw, str):
        raise ValueError(f"{label} must be a string")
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
        for part_label, part in (
            (clip_label, clip_map),
            (f"{clip_label}.look", clip_map.get("look")),
        ):
            # Reading on would open the project with this text gone.
            if isinstance(part, dict) and "text" in part:
                raise ValueError(
                    f"{part_label}.text is not a setting of a text clip: "
                    "rename it to body"
                )
        start = _parse_text_clip_time(clip_map, "start", clip_label)
        end = _parse_text_clip_time(clip_map, "end", clip_label)
        if end <= start:
            raise ValueError(f"{clip_label}.end must be after its start")
        body = _parse_text_content(clip_map.get("body"), ctx, f"{clip_label}.body")
        title = _parse_text_content(
            clip_map.get("title"), ctx, f"{clip_label}.title"
        )
        look = parse_section(clip_map, TEXT_LOOK_SECTION, ctx, clip_label)
        clips.append(TextClip(start, end, body, title, look=look))
    try:
        return ordered_clips(clips)
    except ValueError as exc:
        raise ValueError(f"{label}: {exc}") from exc


def _dump_text_clip(clip: TextClip, ctx: PersistCtx) -> dict[str, Any]:
    dumped: dict[str, Any] = {"start": clip.start, "end": clip.end}
    if clip.title:
        dumped["title"] = _dump_text_content(clip.title, ctx)
    if clip.body:
        dumped["body"] = _dump_text_content(clip.body, ctx)
    dumped["look"] = dump_section(TEXT_LOOK_SECTION, {"look": asdict(clip.look)}, ctx)
    return dumped


def dump_text_clips(clips: TextClips, ctx: PersistCtx) -> list[dict[str, Any]]:
    """*clips* as a project file has them."""
    return [_dump_text_clip(clip, ctx) for clip in clips]


TEXT_LOOK_FIELDS: tuple[SectionDescriptor, ...] = (
    SectionDescriptor(
        yaml_key="title",
        fields=(
            *_text_style_fields(DEFAULT_TEXT_TITLE_FONT_SIZE),
            FieldDescriptor(
                "margin_bottom",
                DEFAULT_TEXT_TITLE_MARGIN_BOTTOM,
                parse_non_negative_int,
                dump_scalar,
            ),
        ),
        build=_build_text_layer_title,
    ),
    SectionDescriptor(
        yaml_key="body",
        fields=(
            *_text_style_fields(DEFAULT_TEXT_BODY_FONT_SIZE),
            FieldDescriptor(
                "align",
                DEFAULT_TEXT_LAYER_ALIGN,
                _parse_text_align,
                dump_scalar,
            ),
        ),
        build=_build_text_layer_body,
    ),
    TEXT_BACKGROUND_SECTION,
    SectionDescriptor(
        yaml_key="animation",
        fields=_text_animation_fields(),
        build=_build_text_layer_animation,
    ),
    TEXT_PLACEMENT_SECTION,
)

TEXT_LOOK_SECTION = SectionDescriptor(
    yaml_key="look",
    fields=TEXT_LOOK_FIELDS,
    build=lambda parsed: TextLook(**parsed),
)

TEXT_LAYER_FIELDS: tuple[SchemaField, ...] = (
    # No default: ``parse_layers_section`` refuses a layer without one.
    FieldDescriptor("id", None, parse_scalar, dump_scalar),
    FieldDescriptor(
        "name",
        DEFAULT_TEXT_LAYER_NAME,
        _parse_text_layer_string,
        dump_scalar,
    ),
    FieldDescriptor(
        "enabled",
        DEFAULT_TEXT_LAYER_ENABLED,
        lambda raw, _ctx, _label: bool(raw),
        dump_scalar,
    ),
    FieldDescriptor(
        "locked",
        DEFAULT_TEXT_LAYER_LOCKED,
        lambda raw, _ctx, _label: bool(raw),
        dump_scalar,
    ),
    FieldDescriptor("clips", (), _parse_text_clips, dump_text_clips),
)


def parse_text_layer(layer_raw: dict[str, Any], ctx: ParseCtx, label: str) -> Any:
    """One text layer. Its id and type are already checked."""
    from cleave.config import TextLayerConfig

    for section in TEXT_LOOK_FIELDS:
        if section.yaml_key in layer_raw:
            raise ValueError(
                f"{label}.{section.yaml_key} is not a setting of a text layer: "
                "each of its clips has its own, under look"
            )
    return TextLayerConfig(
        **parse_section_fields(layer_raw, TEXT_LAYER_FIELDS, ctx, label)
    )


@lru_cache(maxsize=1)
def new_credits_look() -> TextLook:
    """The look of the credits a new project starts with, in the bottom left."""
    return parse_section({"look": NEW_TEXT_LOOK}, TEXT_LOOK_SECTION, ParseCtx(), "clip")


@lru_cache(maxsize=1)
def new_text_look() -> TextLook:
    """The look of a new text layer's first clip: that of a new project's
    credits, in the middle of the frame."""
    look = new_credits_look()
    return replace(look, placement=card_at_spot(look.placement, NEW_TEXT_SPOT))


def new_text_layer(layer_id: str, name: str, clips: TextClips) -> Any:
    from cleave.config import TextLayerConfig

    return TextLayerConfig(
        layer_id, name, DEFAULT_TEXT_LAYER_ENABLED, DEFAULT_TEXT_LAYER_LOCKED, clips
    )


def persist_text_layers(ctx: PersistCtx) -> list[dict[str, Any]]:
    """The text layers, front to back."""
    fields = tuple(
        field
        for field in TEXT_LAYER_FIELDS
        if ctx.text_clips or field.yaml_key != "clips"
    )
    return [
        {
            "id": layer.id,
            "type": TEXT_TYPE,
            **dump_section_fields(fields, vars(layer), ctx),
        }
        for layer in ctx.session.text.text_layers
    ]
