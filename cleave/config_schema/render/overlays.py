"""Render overlay YAML parse, serialize, and defaults."""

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
    parse_section_fields,
    section_field_defaults,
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
from cleave.text_tracks import TextClip, TextClips, ordered_clips

OverlayCardName = Literal["opening_card", "closing_card"]
OVERLAY_CARD_NAMES: tuple[OverlayCardName, ...] = ("opening_card", "closing_card")

DEFAULT_RENDER_OVERLAY_TITLE = "Cleave Final Render"
DEFAULT_RENDER_OVERLAY_BODY = (
    "Place anything you like here\n"
    "Like musician names, year of release etc."
)
DEFAULT_RENDER_OVERLAY_APPEAR_AT = 10.0
# A closing card's ends-at: seconds from the song start, or "end" (None) for the
# song's last whole second, which a card keeps until its time is set.
RENDER_OVERLAY_ENDS_AT_END = "end"
DEFAULT_RENDER_OVERLAY_ENDS_AT: float | None = None
DEFAULT_RENDER_OVERLAY_DISPLAY_TIME = 30.0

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
DEFAULT_RENDER_OVERLAY_CARD_ENABLED = True

TextAlign = Literal["left", "centre", "right"]
TEXT_ALIGNS: tuple[TextAlign, ...] = ("left", "centre", "right")
# A card's text is always on the left. Only text tracks have the setting.
DEFAULT_RENDER_OVERLAY_CARD_TEXT_ALIGN: TextAlign = "left"
DEFAULT_RENDER_TEXT_TRACK_ALIGN: TextAlign = "centre"
DEFAULT_RENDER_TEXT_TRACK_NAME = "Text"
DEFAULT_RENDER_TEXT_TRACK_ENABLED = True
DEFAULT_RENDER_OVERLAYS_LOCKED = False
# What Add text makes: words in the middle of the frame, to drag from there.
NEW_TEXT_CLIP_TEXT = "Text"
NEW_TEXT_CLIP_SEC = 5.0
NEW_TEXT_TRACK_SPOT: CardAnchor = "centre"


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
    label: str = "render.overlays.animation.type",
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
    label: str = "render.overlays.animation.slide-direction",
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
    label: str = "render.overlays.animation.easing",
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


def _build_render_overlay_text_block(parsed: dict[str, Any]) -> Any:
    from cleave.config import RenderOverlayTextBlockConfig

    return RenderOverlayTextBlockConfig(
        content=parsed["content"],
        font=parsed["font"],
        font_size=parsed["font_size"],
        colour=parsed["colour"],
        background_colour=parsed["background_colour"],
        margin_bottom=parsed["margin_bottom"],
    )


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


def _build_render_overlay_animation_config(parsed: dict[str, Any]) -> Any:
    from cleave.config import RenderOverlayAnimationConfig

    return RenderOverlayAnimationConfig(
        type=parsed["type"],
        slide_direction=parsed["slide_direction"],
        duration=parsed["duration"],
        easing=parsed["easing"],
        appear_at=parsed["appear_at"],
        display_time=parsed["display_time"],
    )


def _build_render_overlay_closing_animation_config(parsed: dict[str, Any]) -> Any:
    from cleave.config import RenderOverlayClosingAnimationConfig

    return RenderOverlayClosingAnimationConfig(
        type=parsed["type"],
        slide_direction=parsed["slide_direction"],
        duration=parsed["duration"],
        easing=parsed["easing"],
        ends_at=parsed["ends_at"],
        display_time=parsed["display_time"],
    )


def _build_render_overlay_card_config(parsed: dict[str, Any]) -> Any:
    from cleave.config import RenderOverlayCardConfig

    return RenderOverlayCardConfig(
        enabled=parsed["enabled"],
        title=parsed["title"],
        body=parsed["body"],
        animation=parsed["animation"],
        placement=parsed["placement"],
        background=parsed["background"],
    )


def _build_render_overlays_config(parsed: dict[str, Any]) -> Any:
    from cleave.config import RenderOverlaysConfig

    return RenderOverlaysConfig(
        opening_card=parsed["opening_card"],
        closing_card=parsed["closing_card"],
        text_tracks=parsed["text_tracks"],
        locked=parsed["locked"],
    )


def _overlay_text_style_fields(
    *,
    font_size_default: int,
    colour_yaml_key: str,
    colour_alt_keys: tuple[str, ...],
) -> tuple[FieldDescriptor, ...]:
    return (
        FieldDescriptor(
            "font",
            DEFAULT_RENDER_OVERLAY_FONT,
            _parse_overlay_font,
            dump_scalar,
        ),
        FieldDescriptor(
            "font-size",
            font_size_default,
            parse_non_negative_int,
            dump_scalar,
            attr_key="font_size",
        ),
        FieldDescriptor(
            colour_yaml_key,
            DEFAULT_RENDER_OVERLAY_TEXT_COLOUR,
            lambda raw, ctx, label: parse_hex_colour(raw, label),
            dump_hex_colour,
            yaml_alt_keys=colour_alt_keys,
            attr_key="colour",
        ),
        FieldDescriptor(
            "background-colour",
            None,
            _parse_optional_background_colour,
            dump_hex_colour,
            attr_key="background_colour",
            omit_when=lambda value: value is None,
        ),
    )


def _overlay_text_block_fields(
    *,
    content_default: str,
    font_size_default: int,
    colour_yaml_key: str,
    colour_alt_keys: tuple[str, ...],
    margin_bottom_default: int,
    include_margin_bottom_in_dump: bool,
) -> tuple[FieldDescriptor, ...]:
    return (
        FieldDescriptor(
            "content",
            content_default,
            _parse_overlay_content,
            _dump_overlay_content,
        ),
        *_overlay_text_style_fields(
            font_size_default=font_size_default,
            colour_yaml_key=colour_yaml_key,
            colour_alt_keys=colour_alt_keys,
        ),
        FieldDescriptor(
            "margin-bottom",
            margin_bottom_default,
            parse_non_negative_int,
            dump_scalar,
            attr_key="margin_bottom",
            omit_when=(lambda value: value == 0)
            if not include_margin_bottom_in_dump
            else None,
        ),
    )


RENDER_OVERLAY_TITLE_SECTION = SectionDescriptor(
    yaml_key="title",
    fields=_overlay_text_block_fields(
        content_default=DEFAULT_RENDER_OVERLAY_TITLE,
        font_size_default=DEFAULT_RENDER_OVERLAY_TITLE_FONT_SIZE,
        colour_yaml_key="font-colour",
        colour_alt_keys=("colour",),
        margin_bottom_default=DEFAULT_RENDER_OVERLAY_TITLE_MARGIN_BOTTOM,
        include_margin_bottom_in_dump=True,
    ),
    build=_build_render_overlay_text_block,
    optional=True,
    default_factory=lambda: _build_render_overlay_text_block(
        section_field_defaults(RENDER_OVERLAY_TITLE_SECTION)
    ),
)

RENDER_OVERLAY_BODY_SECTION = SectionDescriptor(
    yaml_key="body",
    fields=_overlay_text_block_fields(
        content_default=DEFAULT_RENDER_OVERLAY_BODY,
        font_size_default=DEFAULT_RENDER_OVERLAY_BODY_FONT_SIZE,
        colour_yaml_key="colour",
        colour_alt_keys=("font-colour",),
        margin_bottom_default=0,
        include_margin_bottom_in_dump=False,
    ),
    build=_build_render_overlay_text_block,
    optional=True,
    default_factory=lambda: _build_render_overlay_text_block(
        section_field_defaults(RENDER_OVERLAY_BODY_SECTION)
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
        # Kept while wrap is off. Null until it is first set: a save merges into
        # the project file, so a key left out would keep its old value.
        FieldDescriptor(
            "wrap-width",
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
            "slide-direction",
            DEFAULT_RENDER_OVERLAY_SLIDE_DIRECTION,
            _parse_render_overlay_slide_direction,
            dump_scalar,
            attr_key="slide_direction",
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


def _parse_render_overlay_ends_at(
    raw: Any, ctx: ParseCtx, label: str
) -> float | None:
    if isinstance(raw, str) and raw.strip() == RENDER_OVERLAY_ENDS_AT_END:
        return None
    return parse_non_negative_float(raw, ctx, label)


def _dump_render_overlay_ends_at(value: float | None, ctx: PersistCtx) -> Any:
    return RENDER_OVERLAY_ENDS_AT_END if value is None else value


def _render_overlay_display_time_field() -> FieldDescriptor:
    return FieldDescriptor(
        "display-time",
        DEFAULT_RENDER_OVERLAY_DISPLAY_TIME,
        parse_non_negative_float,
        dump_scalar,
        attr_key="display_time",
    )


RENDER_OVERLAY_OPENING_ANIMATION_SECTION = SectionDescriptor(
    yaml_key="animation",
    fields=(
        *_render_overlay_animation_shared_fields(),
        FieldDescriptor(
            "appear-at",
            DEFAULT_RENDER_OVERLAY_APPEAR_AT,
            parse_non_negative_float,
            dump_scalar,
            attr_key="appear_at",
        ),
        _render_overlay_display_time_field(),
    ),
    build=_build_render_overlay_animation_config,
    optional=True,
    default_factory=lambda: _build_render_overlay_animation_config(
        section_field_defaults(RENDER_OVERLAY_OPENING_ANIMATION_SECTION)
    ),
)

RENDER_OVERLAY_CLOSING_ANIMATION_SECTION = SectionDescriptor(
    yaml_key="animation",
    fields=(
        *_render_overlay_animation_shared_fields(),
        FieldDescriptor(
            "ends-at",
            DEFAULT_RENDER_OVERLAY_ENDS_AT,
            _parse_render_overlay_ends_at,
            _dump_render_overlay_ends_at,
            attr_key="ends_at",
        ),
        _render_overlay_display_time_field(),
    ),
    build=_build_render_overlay_closing_animation_config,
    optional=True,
    default_factory=lambda: _build_render_overlay_closing_animation_config(
        section_field_defaults(RENDER_OVERLAY_CLOSING_ANIMATION_SECTION)
    ),
)


def _render_overlay_card_fields(
    animation_section: SectionDescriptor,
) -> tuple[SchemaField, ...]:
    return (
        FieldDescriptor(
            "enabled",
            DEFAULT_RENDER_OVERLAY_CARD_ENABLED,
            lambda raw, _ctx, _label: bool(raw),
            dump_scalar,
        ),
        RENDER_OVERLAY_TITLE_SECTION,
        RENDER_OVERLAY_BODY_SECTION,
        animation_section,
        RENDER_OVERLAY_PLACEMENT_SECTION,
        RENDER_OVERLAY_BACKGROUND_SECTION,
    )


RENDER_OVERLAY_OPENING_CARD_FIELDS: tuple[SchemaField, ...] = (
    _render_overlay_card_fields(RENDER_OVERLAY_OPENING_ANIMATION_SECTION)
)

RENDER_OVERLAY_CLOSING_CARD_FIELDS: tuple[SchemaField, ...] = (
    _render_overlay_card_fields(RENDER_OVERLAY_CLOSING_ANIMATION_SECTION)
)

RENDER_OVERLAY_OPENING_CARD_SECTION = SectionDescriptor(
    yaml_key="opening-card",
    fields=RENDER_OVERLAY_OPENING_CARD_FIELDS,
    build=_build_render_overlay_card_config,
    optional=True,
    default_factory=lambda: _build_render_overlay_card_config(
        parse_section_fields(
            {},
            RENDER_OVERLAY_OPENING_CARD_FIELDS,
            ParseCtx(),
            "render.overlays.opening-card",
        )
    ),
    attr_key="opening_card",
)

RENDER_OVERLAY_CLOSING_CARD_SECTION = SectionDescriptor(
    yaml_key="closing-card",
    fields=RENDER_OVERLAY_CLOSING_CARD_FIELDS,
    build=_build_render_overlay_card_config,
    optional=True,
    default_factory=lambda: _build_render_overlay_card_config(
        parse_section_fields(
            {},
            RENDER_OVERLAY_CLOSING_CARD_FIELDS,
            ParseCtx(),
            "render.overlays.closing-card",
        )
    ),
    attr_key="closing_card",
)



def _build_render_text_track_style(parsed: dict[str, Any]) -> Any:
    from cleave.config import RenderTextTrackStyleConfig

    return RenderTextTrackStyleConfig(**parsed)


def _build_render_text_track_animation(parsed: dict[str, Any]) -> Any:
    from cleave.config import RenderTextTrackAnimationConfig

    return RenderTextTrackAnimationConfig(**parsed)


def _parse_text_align(raw: Any, ctx: ParseCtx, label: str) -> TextAlign:
    if raw not in TEXT_ALIGNS:
        allowed = ", ".join(f"'{item}'" for item in TEXT_ALIGNS)
        raise ValueError(f"{label} must be one of: {allowed}")
    return raw


def _parse_text_track_string(raw: Any, ctx: ParseCtx, label: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return raw


def _parse_text_clip_time(clip_map: dict[str, Any], key: str, label: str) -> float:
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
        clips.append(TextClip(start, end, text))
    try:
        return ordered_clips(clips)
    except ValueError as exc:
        raise ValueError(f"{label}: {exc}") from exc


def _dump_text_clips(clips: list[dict[str, Any]], ctx: PersistCtx) -> Any:
    return [
        {**clip, "text": _dump_overlay_content(clip["text"], ctx)} for clip in clips
    ]


RENDER_TEXT_TRACK_FIELDS: tuple[SchemaField, ...] = (
    # No default: a track without an id is refused.
    FieldDescriptor("id", None, _parse_text_track_string, dump_scalar),
    FieldDescriptor(
        "name",
        DEFAULT_RENDER_TEXT_TRACK_NAME,
        _parse_text_track_string,
        dump_scalar,
    ),
    FieldDescriptor(
        "enabled",
        DEFAULT_RENDER_TEXT_TRACK_ENABLED,
        lambda raw, _ctx, _label: bool(raw),
        dump_scalar,
    ),
    SectionDescriptor(
        yaml_key="text",
        fields=(
            *_overlay_text_style_fields(
                font_size_default=DEFAULT_RENDER_OVERLAY_BODY_FONT_SIZE,
                colour_yaml_key="colour",
                colour_alt_keys=(),
            ),
            FieldDescriptor(
                "align",
                DEFAULT_RENDER_TEXT_TRACK_ALIGN,
                _parse_text_align,
                dump_scalar,
            ),
        ),
        build=_build_render_text_track_style,
    ),
    SectionDescriptor(
        yaml_key="animation",
        fields=_render_overlay_animation_shared_fields(),
        build=_build_render_text_track_animation,
    ),
    RENDER_OVERLAY_PLACEMENT_SECTION,
    RENDER_OVERLAY_BACKGROUND_SECTION,
    FieldDescriptor("clips", (), _parse_text_clips, _dump_text_clips),
)


def _parse_text_tracks(raw: Any, ctx: ParseCtx, label: str) -> tuple[Any, ...]:
    from cleave.config import RenderTextTrackConfig

    if not isinstance(raw, list):
        raise ValueError(f"{label} must be a list")
    tracks: list[RenderTextTrackConfig] = []
    for index, item in enumerate(raw):
        track_label = f"{label}[{index}]"
        parsed = parse_section_fields(
            as_mapping(item, track_label), RENDER_TEXT_TRACK_FIELDS, ctx, track_label
        )
        if parsed["id"] is None:
            raise ValueError(f"{track_label}.id is required")
        if any(track.id == parsed["id"] for track in tracks):
            raise ValueError(f"{track_label}.id '{parsed['id']}' is already in use")
        tracks.append(RenderTextTrackConfig(**parsed))
    return tuple(tracks)


def new_text_track(track_id: str, name: str, clips: TextClips) -> Any:
    """A text track with the default look, placed in the middle of the frame."""
    (track,) = _parse_text_tracks(
        [{"id": track_id, "name": name}], ParseCtx(), "render.overlays.text-tracks"
    )
    return replace(
        track,
        placement=card_at_spot(track.placement, NEW_TEXT_TRACK_SPOT),
        clips=clips,
    )


def _dump_text_tracks(tracks: Any, ctx: PersistCtx) -> list[dict[str, Any]]:
    return [
        dump_section_fields(RENDER_TEXT_TRACK_FIELDS, asdict(track), ctx)
        for track in tracks
    ]


RENDER_OVERLAYS_FIELDS: tuple[SchemaField, ...] = (
    FieldDescriptor(
        "locked",
        DEFAULT_RENDER_OVERLAYS_LOCKED,
        lambda raw, _ctx, _label: bool(raw),
        dump_scalar,
    ),
    RENDER_OVERLAY_OPENING_CARD_SECTION,
    RENDER_OVERLAY_CLOSING_CARD_SECTION,
    FieldDescriptor("text-tracks", (), _parse_text_tracks, _dump_text_tracks),
)


def parse_render_overlays_section(overlays_map: dict[str, Any]) -> Any:
    parsed = parse_section_fields(
        overlays_map,
        RENDER_OVERLAYS_FIELDS,
        ParseCtx(),
        "render.overlays",
    )
    return _build_render_overlays_config(parsed)


def default_render_overlays_config() -> Any:
    return parse_render_overlays_section({})


def _overlay_card_persist_values(runtime: Any) -> dict[str, Any]:
    anim = runtime.animation
    animation_values: dict[str, Any] = {
        "type": anim.type,
        "slide_direction": anim.slide_direction,
        "duration": anim.duration,
        "easing": anim.easing,
        "display_time": anim.display_time,
    }
    if hasattr(anim, "appear_at"):
        animation_values["appear_at"] = anim.appear_at
    else:
        animation_values["ends_at"] = anim.ends_at
    return {
        "enabled": runtime.enabled,
        "title": {
            "content": runtime.title_content,
            "font": runtime.title_font,
            "font_size": runtime.title_font_size,
            "colour": runtime.title_colour,
            "background_colour": runtime.title_background_colour,
            "margin_bottom": runtime.title_margin_bottom,
        },
        "body": {
            "content": runtime.body_content,
            "font": runtime.body_font,
            "font_size": runtime.body_font_size,
            "colour": runtime.body_colour,
            "background_colour": runtime.body_background_colour,
            "margin_bottom": 0,
        },
        "animation": animation_values,
        "placement": asdict(runtime.placement),
        "background": {
            "padding": runtime.background_padding,
            "colour": runtime.background_colour,
            "opacity": runtime.opacity_pct / 100.0,
            "border": {
                "colour": runtime.border_colour,
                "width": runtime.border_width,
            },
        },
    }


def overlays_persist_values(ctx: PersistCtx) -> dict[str, Any]:
    runtime = ctx.session.overlays
    return {
        "locked": runtime.locked,
        "opening_card": _overlay_card_persist_values(runtime.opening_card),
        "closing_card": _overlay_card_persist_values(runtime.closing_card),
        "text_tracks": runtime.text_tracks,
    }


def default_render_overlay_animation_runtime_values() -> dict[str, Any]:
    return {
        "type": DEFAULT_RENDER_OVERLAY_ANIMATION_TYPE,
        "slide_direction": DEFAULT_RENDER_OVERLAY_SLIDE_DIRECTION,
        "duration": DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION,
        "easing": DEFAULT_RENDER_OVERLAY_ANIMATION_EASING,
        "appear_at": DEFAULT_RENDER_OVERLAY_APPEAR_AT,
        "display_time": DEFAULT_RENDER_OVERLAY_DISPLAY_TIME,
    }


def default_render_overlay_closing_animation_runtime_values() -> dict[str, Any]:
    return {
        "type": DEFAULT_RENDER_OVERLAY_ANIMATION_TYPE,
        "slide_direction": DEFAULT_RENDER_OVERLAY_SLIDE_DIRECTION,
        "duration": DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION,
        "easing": DEFAULT_RENDER_OVERLAY_ANIMATION_EASING,
        "ends_at": DEFAULT_RENDER_OVERLAY_ENDS_AT,
        "display_time": DEFAULT_RENDER_OVERLAY_DISPLAY_TIME,
    }


def default_render_overlay_card_runtime_values(
    *,
    closing: bool = False,
) -> dict[str, Any]:
    animation = (
        default_render_overlay_closing_animation_runtime_values()
        if closing
        else default_render_overlay_animation_runtime_values()
    )
    return {
        "enabled": DEFAULT_RENDER_OVERLAY_CARD_ENABLED,
        "placement": DEFAULT_RENDER_OVERLAY_PLACEMENT,
        "title_font_size": DEFAULT_RENDER_OVERLAY_TITLE_FONT_SIZE,
        "title_font": DEFAULT_RENDER_OVERLAY_FONT,
        "title_margin_bottom": DEFAULT_RENDER_OVERLAY_TITLE_MARGIN_BOTTOM,
        "body_font_size": DEFAULT_RENDER_OVERLAY_BODY_FONT_SIZE,
        "body_font": DEFAULT_RENDER_OVERLAY_FONT,
        "body_content": DEFAULT_RENDER_OVERLAY_BODY,
        "opacity_pct": int(round(DEFAULT_RENDER_OVERLAY_BACKGROUND_OPACITY * 100)),
        "border_width": DEFAULT_RENDER_OVERLAY_BORDER_WIDTH,
        "title_content": DEFAULT_RENDER_OVERLAY_TITLE,
        "title_colour": DEFAULT_RENDER_OVERLAY_TEXT_COLOUR,
        "title_background_colour": None,
        "body_colour": DEFAULT_RENDER_OVERLAY_TEXT_COLOUR,
        "body_background_colour": None,
        "background_colour": DEFAULT_RENDER_OVERLAY_BACKGROUND_COLOUR,
        "background_padding": DEFAULT_RENDER_OVERLAY_BACKGROUND_PADDING,
        "border_colour": DEFAULT_RENDER_OVERLAY_BORDER_COLOUR,
        "animation": animation,
    }


def default_render_overlays_runtime_values() -> dict[str, Any]:
    return {
        "opening_card": default_render_overlay_card_runtime_values(closing=False),
        "closing_card": default_render_overlay_card_runtime_values(closing=True),
        "locked": DEFAULT_RENDER_OVERLAYS_LOCKED,
    }
