"""Overlay card config builders shared by overlay card and render tests."""

from __future__ import annotations

from cleave.config_schema.render.overlays import (
    DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION,
    DEFAULT_RENDER_OVERLAY_PLACEMENT,
)
from cleave.placement import CardPlacement
from cleave.config import (
    RenderOverlayAnimationConfig,
    RenderOverlayBackgroundConfig,
    RenderOverlayBorderConfig,
    RenderOverlayCardConfig,
    RenderOverlayClosingAnimationConfig,
    RenderOverlaysConfig,
    RenderOverlayTextBlockConfig,
    RenderTextTrackAnimationConfig,
    RenderTextTrackConfig,
    RenderTextTrackStyleConfig,
)
from cleave.text_tracks import TextClip


def text_block(
    content: str,
    *,
    font: str = "monospace",
    font_size: int = 10,
    colour: tuple[int, int, int] = (255, 170, 0),
    background_colour: tuple[int, int, int] | None = None,
    margin_bottom: int = 0,
) -> RenderOverlayTextBlockConfig:
    return RenderOverlayTextBlockConfig(
        content=content,
        font=font,
        font_size=font_size,
        colour=colour,
        background_colour=background_colour,
        margin_bottom=margin_bottom,
    )


def opening_card_cfg(
    *,
    enabled: bool = True,
    appear_at: float = 10.0,
    display_time: float = 30.0,
    animation_type: str = "fade",
    slide_direction: str = "left",
    duration: float = DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION,
    easing: str = "expo",
    placement: CardPlacement = DEFAULT_RENDER_OVERLAY_PLACEMENT,
    padding: int = 10,
    title_font_size: int = 12,
    body_font_size: int = 10,
    opacity: float = 1.0,
    border_width: int = 2,
    title_background_colour: tuple[int, int, int] | None = None,
) -> RenderOverlayCardConfig:
    return RenderOverlayCardConfig(
        enabled=enabled,
        title=text_block(
            "Title",
            font_size=title_font_size,
            background_colour=title_background_colour,
        ),
        body=text_block("Line one\nLine two", font_size=body_font_size),
        animation=RenderOverlayAnimationConfig(
            type=animation_type,  # type: ignore[arg-type]
            slide_direction=slide_direction,  # type: ignore[arg-type]
            duration=duration,
            easing=easing,  # type: ignore[arg-type]
            appear_at=appear_at,
            display_time=display_time,
        ),
        placement=placement,
        background=RenderOverlayBackgroundConfig(
            padding=padding,
            colour=(34, 51, 68),
            opacity=opacity,
            border=RenderOverlayBorderConfig(colour=(200, 100, 50), width=border_width),
        ),
    )


def closing_card_cfg(
    *,
    enabled: bool = True,
    ends_at: float | None = None,
    display_time: float = 30.0,
    animation_type: str = "fade",
    slide_direction: str = "left",
    duration: float = DEFAULT_RENDER_OVERLAY_ANIMATION_DURATION,
    easing: str = "expo",
    placement: CardPlacement = DEFAULT_RENDER_OVERLAY_PLACEMENT,
) -> RenderOverlayCardConfig:
    return RenderOverlayCardConfig(
        enabled=enabled,
        title=text_block("Title"),
        body=text_block("Line one\nLine two"),
        animation=RenderOverlayClosingAnimationConfig(
            type=animation_type,  # type: ignore[arg-type]
            slide_direction=slide_direction,  # type: ignore[arg-type]
            duration=duration,
            easing=easing,  # type: ignore[arg-type]
            ends_at=ends_at,
            display_time=display_time,
        ),
        placement=placement,
        background=RenderOverlayBackgroundConfig(
            padding=10,
            colour=(34, 51, 68),
            opacity=1.0,
            border=RenderOverlayBorderConfig(colour=(200, 100, 50), width=2),
        ),
    )


def overlays_cfg(
    *,
    opening: RenderOverlayCardConfig | None = None,
    closing: RenderOverlayCardConfig | None = None,
    locked: bool = False,
) -> RenderOverlaysConfig:
    return RenderOverlaysConfig(
        opening_card=opening if opening is not None else opening_card_cfg(),
        closing_card=closing if closing is not None else closing_card_cfg(),
        locked=locked,
    )


def text_track(
    *clips: TextClip,
    track_id: str = "text_1",
    enabled: bool = True,
    align: str = "centre",
    font_size: int = 30,
    animation_type: str = "fade",
    duration: float = 0.5,
    placement: CardPlacement = CardPlacement("bottom", 0.5, 0.9),
    background_colour: tuple[int, int, int] | None = None,
) -> RenderTextTrackConfig:
    return RenderTextTrackConfig(
        id=track_id,
        name="Lyrics",
        enabled=enabled,
        text=RenderTextTrackStyleConfig(
            font="monospace",
            font_size=font_size,
            colour=(255, 170, 0),
            background_colour=background_colour,
            align=align,  # type: ignore[arg-type]
        ),
        animation=RenderTextTrackAnimationConfig(
            type=animation_type,  # type: ignore[arg-type]
            slide_direction="left",
            duration=duration,
            easing="linear",
        ),
        placement=placement,
        background=RenderOverlayBackgroundConfig(
            padding=10,
            colour=(34, 51, 68),
            opacity=0.5,
            border=RenderOverlayBorderConfig(colour=(200, 100, 50), width=2),
        ),
        clips=clips,
    )
